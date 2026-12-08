"""Small loopback-only publishing service behind Caddy."""
import base64
import binascii
import html
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import account
import addresses
import coding
import feeds
import management
from markdown_table import PipeTable

ROOT = Path(__file__).resolve().parent
SITE = Path(os.environ.get("KWONYC_SITE", ROOT.parent / "site"))
DB = Path(os.environ.get("KWONYC_DB", ROOT / "blog.sqlite3"))
ORIGIN = os.environ.get("KWONYC_ORIGIN", "https://studiokwonyc.com")
CATEGORIES = {"camp": "SK 네트웍스 Family AI 캠프 39기", "life": "일상"}
IMAGE = re.compile(r"!\[([^\]]*)\]\((attachment-[a-z0-9-]+)\)")
MAX_REQUEST = 12 * 1024 * 1024
PRACTICE_PAGES = ("/coding", "/coding/", "/coding/index.html")
PRACTICE_ASSETS = {
    "/coding/practice.css": ("practice/practice.css", "text/css"),
    "/coding/practice.js": ("practice/practice.js", "text/javascript"),
    "/coding/problems.json": ("practice/problems.json", "application/json"),
}


def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    with closing(connect()) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS drafts (slug TEXT PRIMARY KEY, content TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS posts (slug TEXT PRIMARY KEY, content TEXT NOT NULL, published TEXT NOT NULL);
        """)
        account.initialize(db)


def picture(value):
    header, sep, payload = value.partition(",")
    if not sep or not header.startswith("data:") or not header.endswith(";base64"):
        raise ValueError("이미지 형식을 확인해 주세요.")
    mime = header[5:-7]
    try:
        data = base64.b64decode(payload, validate=True)
    except binascii.Error as error:
        raise ValueError("이미지를 읽을 수 없어요.") from error
    signatures = {
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/gif": data.startswith((b"GIF87a", b"GIF89a")),
        "image/webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    }
    if not signatures.get(mime) or len(data) > 1024 * 1024:
        raise ValueError("사진은 1MB 이하의 PNG, JPG, GIF, WebP를 사용해 주세요.")
    return mime, data


def validate(raw, publishing=False):
    if not isinstance(raw, dict):
        raise ValueError("원고 정보를 읽을 수 없어요.")
    result = {}
    for key, maximum in {"title": 140, "summary": 180, "body": 100_000, "category": 12}.items():
        value = raw.get(key, "")
        if not isinstance(value, str) or len(value) > maximum:
            raise ValueError("원고의 입력 길이를 확인해 주세요.")
        result[key] = value.strip()
    if result["category"] not in CATEGORIES or not result["title"]:
        raise ValueError("제목과 카테고리를 입력해 주세요.")
    if publishing and not result["body"]:
        raise ValueError("발행할 본문을 입력해 주세요.")
    images = raw.get("images", {})
    if not isinstance(images, dict) or len(images) > 8:
        raise ValueError("사진은 한 글에 최대 8장까지 넣을 수 있어요.")
    result["images"] = {}
    for key, value in images.items():
        if not re.fullmatch(r"attachment-[a-z0-9-]+", key) or not isinstance(value, str):
            raise ValueError("사진 정보가 올바르지 않아요.")
        picture(value)
        result["images"][key] = value
    references = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", result["body"])
    if publishing and any(key not in images for key in references):
        raise ValueError("본문에 빠진 사진을 다시 첨부해 주세요.")
    return result


def inline(text):
    tokens = re.compile(
        r"\\[!" + '"' + r"#$%&'()*+,\-./:;<=>?@\[\]\\^_\x60{|}~]"
        r"|(\x60+)(?!\x60)(.+?)(?<!\x60)\1(?!\x60)"
        r"|\[([^\]]+)\]\((https?://[^\s)]+)\)"
        r"|\*\*(?=\S)(.+?)(?<=\S)\*\*"
        r"|(?<!\*)\*(?=\S)([^*]+?)(?<=\S)\*(?!\*)"
    )
    parts, start = [], 0
    for match in tokens.finditer(text):
        parts.append(html.escape(text[start:match.start()]))
        token = match[0]
        if token.startswith("\\"):
            parts.append(html.escape(token[1:]))
        elif match[1]:
            code = match[2]
            if code.startswith(" ") and code.endswith(" ") and code.strip():
                code = code[1:-1]
            parts.append(f"<code>{html.escape(code)}</code>")
        elif match[3]:
            parts.append(f'<a href="{html.escape(match[4])}" rel="noopener noreferrer">{html.escape(match[3])}</a>')
        elif match[5]:
            parts.append(f"<strong>{html.escape(match[5])}</strong>")
        elif match[6]:
            parts.append(f"<em>{html.escape(match[6])}</em>")
        start = match.end()
    parts.append(html.escape(text[start:]))
    return "".join(parts)


def render(body, slug, images, preview=False, *, media_origin=""):
    blocks, paragraph, items = [], [], []
    list_tag, list_start, fence = None, None, None
    code_language = ""
    code = []
    table = None

    def flush():
        nonlocal list_tag, table
        if paragraph:
            blocks.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()
        if items:
            start = f' start="{list_start}"' if list_tag == "ol" and list_start != 1 else ""
            blocks.append(f"<{list_tag}{start}>" + "".join(f"<li>{inline(item)}</li>" for item in items) + f"</{list_tag}>")
            items.clear()
            list_tag = None
        if table is not None:
            blocks.append(table.render(inline))
            table = None

    def code_block():
        language = f' data-language="{code_language}"' if code_language else ""
        blocks.append(f"<pre><code{language}>" + html.escape("\n".join(code)) + "</code></pre>")
        code.clear()

    for line in body.splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}[ \t]*", line):
                code_block()
                fence = None
            else:
                code.append(line)
            continue
        opening = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if opening:
            flush()
            fence = opening[1]
            language = re.match(r"\s*([a-zA-Z][a-zA-Z0-9_+.#-]*)(?=\s|$)", opening[2])
            code_language = language[1].lower() if language else ""
            continue
        setext = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", line)
        if setext and paragraph:
            blocks.append("<h2>" + inline(" ".join(paragraph)) + "</h2>")
            paragraph.clear()
            continue
        if paragraph:
            candidate = PipeTable.open(paragraph[-1], line)
            if candidate is not None:
                paragraph.pop()
                flush()
                table = candidate
                continue
        if re.fullmatch(r" {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})", line):
            flush()
            blocks.append("<hr>")
            continue
        bullet = re.match(r"^ {0,3}(?:([-*+])|([0-9]{1,9})[.)])[ \t]+(.+)$", line)
        if bullet:
            tag = "ol" if bullet[2] else "ul"
            if paragraph or table is not None or (list_tag and list_tag != tag):
                flush()
            if not list_tag:
                list_tag = tag
                list_start = int(bullet[2]) if bullet[2] else None
            items.append(bullet[3])
            continue
        if items:
            flush()
        heading = re.match(r"^ {0,3}(#{1,6})[ \t]+(.*)$", line)
        image = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", line.strip())
        quote_line = re.match(r"^ {0,3}>[ \t]?(.*)$", line)
        if heading or image or quote_line or not line.strip():
            flush()
            if heading:
                level = max(2, len(heading[1]))
                label = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2])
                blocks.append(f"<h{level}>{inline(label)}</h{level}>")
            elif image:
                alt, key = image.groups()
                if key not in images:
                    if preview:
                        blocks.append(f"<p>첨부할 이미지: {html.escape(alt)}</p>")
                elif preview:
                    blocks.append(f'<img data-attachment="{html.escape(key)}" alt="{html.escape(alt)}">')
                else:
                    source = f"{media_origin}/blog/media/{quote(slug)}/{key}"
                    blocks.append(f'<img src="{html.escape(source)}" alt="{html.escape(alt)}" loading="lazy">')
            elif quote_line:
                blocks.append(f"<blockquote>{inline(quote_line[1])}</blockquote>")
        else:
            if table is not None:
                if table.add_row(line):
                    continue
                flush()
            paragraph.append(line)
    flush()
    if fence:
        code_block()
    return "\n".join(blocks)


def row(post, published):
    category = post["category"]
    return (
        f'<a class="note-row" data-category="{category}" href="{addresses.public_url(post)}">'
        f'<span class="note-category">{CATEGORIES[category]}</span><h3>{html.escape(post["title"])}</h3>'
        f'<time class="note-date">{published[:10]}</time><span class="note-arrow" aria-hidden="true">↗</span></a>'
    )


def get_posts(db):
    sql = """SELECT drafts.content, posts.content AS public
             FROM drafts LEFT JOIN posts USING (slug)
             ORDER BY json_extract(drafts.content, '$.updatedAt') DESC, drafts.rowid DESC"""
    posts = []
    for record in db.execute(sql):
        draft = json.loads(record["content"])
        public = json.loads(record["public"]) if record["public"] else None
        posts.append({
            "slug": draft["slug"], "title": draft["title"], "categoryLabel": CATEGORIES[draft["category"]],
            "published": bool(public), "url": addresses.public_url(public) if public else None,
            "previousUrl": addresses.previous_url(public) if public else None,
        })
    return posts


def category_links(selected):
    entries = [("/blog/", "전체")] + [(f"/blog/{address}/", CATEGORIES[key]) for key, address in addresses.CATEGORY_PATHS.items()]
    links = [
        f'<a href="{href}"' + (' aria-current="page"' if href == selected else '') + f'>{label}</a>'
        for href, label in entries
    ]
    return '<nav class="blog-category-links" aria-label="글 카테고리">' + "".join(links) + '</nav>'


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def respond(self, status, content, mime="text/plain; charset=utf-8", cookie=None):
        data = content.encode("utf-8") if isinstance(content, str) else content
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, status, content, cookie=None):
        self.respond(status, json.dumps(content, ensure_ascii=False), "application/json; charset=utf-8", cookie)

    def redirect_to_login(self):
        self.send_response(303)
        self.send_header("Location", "/admin/login/")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def private_coding(self, method, path):
        if path != "/coding" and not path.startswith("/coding/"):
            return False
        opens_page = method == "GET" and path in PRACTICE_PAGES
        with closing(connect()) as db:
            if not account.authorized(db, self.headers):
                if opens_page:
                    self.redirect_to_login()
                else:
                    self.json(401, {"code": "admin_required", "error": "관리자 로그인이 필요해요."})
                return True
        if coding.handle(self, method, path, DB, ORIGIN):
            return True
        if opens_page:
            return self.serve_admin_file("practice/index.html", "text/html")
        if method == "GET" and path in PRACTICE_ASSETS:
            return self.serve_admin_file(*PRACTICE_ASSETS[path])
        self.respond(404, "Not found")
        return True

    def private_page(self, path):
        pages = {
            "/admin/login/": ("login.html", "text/html"),
            "/admin/settings/": ("settings.html", "text/html"),
            "/admin/write/": ("admin.html", "text/html"),
            "/admin/editor.js": ("editor.js", "text/javascript"),
            "/admin/editor.css": ("editor.css", "text/css"),
            "/admin/account.js": ("account.js", "text/javascript"),
        }
        if path not in pages and path not in management.MENU:
            return False
        if path in ("/admin/login/", "/admin/editor.css", "/admin/account.js"):
            return self.serve_admin_file(*pages[path])
        with closing(connect()) as db:
            if not account.authorized(db, self.headers):
                if path in management.MENU:
                    self.redirect_to_login()
                else:
                    self.json(401, {"error": "관리자 로그인이 필요해요."})
                return True
            if path in ("/admin/", "/admin/posts/", "/admin/traffic/"):
                filters = parse_qs(urlsplit(self.path).query)
                status = filters.get("status", ["all"])[0]
                if status not in ("all", "draft", "published"):
                    status = "all"
                page = management.render(path, get_posts(db), account.traffic(db), status)
                self.respond(200, page, "text/html; charset=utf-8")
                return True
        if path in ("/admin/write/", "/admin/settings/"):
            page = (ROOT / pages[path][0]).read_text(encoding="utf-8")
            self.respond(200, management.frame(page, path), "text/html; charset=utf-8")
            return True
        return self.serve_admin_file(*pages[path])

    def serve_admin_file(self, filename, mime):
        self.respond(200, (ROOT / filename).read_bytes(), mime + "; charset=utf-8")
        return True

    def track(self, db, path, signed_in):
        if self.command == "GET" and not signed_in:
            with db:
                account.view(db, path)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if self.private_coding("GET", path):
            return
        if self.private_page(path):
            return
        with closing(connect()) as db:
            if path == "/sitemap.xml":
                return self.respond(200, feeds.sitemap(db, ORIGIN), "application/xml; charset=utf-8")
            if path == "/rss.xml":
                return self.respond(200, feeds.rss(db, ORIGIN, render), "application/rss+xml; charset=utf-8")
            signed_in = account.authorized(db, self.headers)
            if path.startswith("/admin/api/") and not signed_in:
                return self.json(401, {"error": "관리자 로그인이 필요해요."})
            if path == "/admin/api/traffic":
                return self.json(200, account.traffic(db))
            if path == "/admin/api/posts":
                return self.json(200, get_posts(db))
            if path.startswith("/admin/api/posts/"):
                slug = path.rsplit("/", 1)[-1]
                record = db.execute("SELECT content FROM drafts WHERE slug=?", (slug,)).fetchone()
                return self.json(200, json.loads(record["content"])) if record else self.json(404, {"error": "초안을 찾을 수 없어요."})
            categories = {f"/blog/{address}/": category for category, address in addresses.CATEGORY_PATHS.items()}
            if path == "/blog/" or path in categories:
                page = (SITE / "blog/index.html").read_text(encoding="utf-8")
                self.track(db, path, signed_in)
                page = re.sub(r'<div class="blog-filters".*?</div>', lambda _: category_links(path), page, count=1, flags=re.S)
                selected = categories.get(path)
                items = [(json.loads(item["content"]), item["published"]) for item in db.execute("SELECT content, published FROM posts ORDER BY published DESC")]
                items = [(post, published) for post, published in items if not selected or post["category"] == selected]
                if items:
                    container = '<div class="note-list" id="blog-posts">'
                    page = page.replace(container, container + "".join(row(post, published) for post, published in items), 1)
                    page = page.replace('id="blog-empty"', 'id="blog-empty" hidden', 1)
                return self.respond(200, page, "text/html; charset=utf-8")
            article = re.fullmatch(r"/blog/(posts|ai-camp|life)/([^/]+)/", path)
            media = re.fullmatch(r"/blog/media/([^/]+)/(attachment-[a-z0-9-]+)", path)
            match = article or media
            if match:
                slug = addresses.canonical_slug(article[1], article[2]) if article else media[1]
                record = db.execute("SELECT content, published FROM posts WHERE slug=?", (slug,)).fetchone() if addresses.is_slug(slug) else None
                if record:
                    post = json.loads(record["content"])
                    if media and media[2] in post["images"]:
                        mime, data = picture(post["images"][media[2]])
                        return self.respond(200, data, mime)
                    if article and (article[1] == "posts" or article[1] == post.get("permalinkCategory")):
                        target = addresses.public_url(post)
                        if path != unquote(target):
                            self.send_response(308)
                            self.send_header("Location", target)
                            self.end_headers()
                            return
                        self.track(db, target, signed_in)
                        title = html.escape(post["title"])
                        template = (SITE / "blog/index.html").read_text(encoding="utf-8")
                        content = (
                            '<article class="notes page-section blog-article"><a href="/blog/">← Blog</a>'
                            f'<p class="eyebrow">{CATEGORIES[post["category"]]} · {record["published"][:10]}</p>'
                            f'<h1>{title}</h1><p>{html.escape(post["summary"])}</p>'
                            f'{render(post["body"], post["slug"], post["images"])}</article>'
                        )
                        page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title} · Studio KWONYC</title>", template, count=1)
                        page = re.sub(r'<main id="main">.*?</main>', lambda _: f'<main id="main">{content}</main>', page, count=1, flags=re.S)
                        return self.respond(200, page, "text/html; charset=utf-8")
        return self.respond(404, "Not found")

    def do_POST(self):
        if self.private_coding("POST", unquote(urlsplit(self.path).path)):
            return
        actions = ("/admin/api/save", "/admin/api/publish", "/admin/api/unpublish", "/admin/api/preview", "/admin/api/login", "/admin/api/logout", "/admin/api/password")
        if self.path not in actions:
            return self.respond(404, "Not found")
        if self.headers.get("X-Editor-Request") != "1" or self.headers.get("Origin") != ORIGIN or self.headers.get_content_type() != "application/json":
            return self.json(403, {"error": "허용되지 않은 요청이에요."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            small_request = self.path.endswith(("/login", "/logout", "/password", "/unpublish"))
            if not 0 < size <= (4096 if small_request else MAX_REQUEST):
                return self.json(413, {"error": "원고와 이미지 용량이 너무 커요."})
            raw = json.loads(self.rfile.read(size))
            if not isinstance(raw, dict):
                raise ValueError("요청 데이터를 확인해 주세요.")
            if self.path.endswith("/preview"):
                with closing(connect()) as db:
                    if not account.authorized(db, self.headers):
                        return self.json(401, {"error": "관리자 로그인이 필요해요."})
                body, images = raw.get("body"), raw.get("images", [])
                if not isinstance(body, str) or len(body) > 100_000 or not isinstance(images, list) or len(images) > 8 or any(
                    not isinstance(key, str) or not re.fullmatch(r"attachment-[a-z0-9-]+", key) for key in images
                ):
                    raise ValueError("미리보기 원고나 첨부 사진을 확인해 주세요.")
                return self.json(200, {"html": render(body, "", images, preview=True)})
            with closing(connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if self.path.endswith("/login"):
                    result = account.log_in(db, raw)
                    db.commit()
                    return self.json(*result)
                if not account.authorized(db, self.headers):
                    return self.json(401, {"error": "관리자 로그인이 필요해요."})
                if self.path.endswith("/password"):
                    result = account.change_password(db, raw)
                    db.commit()
                    return self.json(*result)
                if self.path.endswith("/logout"):
                    db.execute("DELETE FROM admin_sessions WHERE token=?", (account.session_key(self.headers),))
                    db.commit()
                    return self.json(200, {"ok": True}, account.cookie())
                if self.path.endswith("/unpublish"):
                    slug = raw.get("slug", "") if isinstance(raw, dict) else ""
                    if not addresses.is_slug(slug):
                        raise ValueError("글 주소를 확인해 주세요.")
                    published = db.execute("SELECT content FROM posts WHERE slug=?", (slug,)).fetchone()
                    draft = db.execute("SELECT content FROM drafts WHERE slug=?", (slug,)).fetchone()
                    if published and draft:
                        data = json.loads(draft["content"])
                        data["permalinkCategory"] = json.loads(published["content"]).get("permalinkCategory", "posts")
                        db.execute("UPDATE drafts SET content=? WHERE slug=?", (json.dumps(data, ensure_ascii=False), slug))
                    db.execute("DELETE FROM posts WHERE slug=?", (slug,))
                    db.commit()
                    return self.json(200, {"slug": slug, "published": False})
                publishing = self.path.endswith("/publish")
                data = validate(raw, publishing)
                slug = raw.get("originalSlug")
                previous = None
                if slug:
                    if not addresses.is_slug(slug):
                        raise ValueError("글 주소를 확인해 주세요.")
                    previous = db.execute("SELECT content FROM drafts WHERE slug=?", (slug,)).fetchone()
                    if not previous:
                        return self.json(404, {"error": "기존 원고를 찾을 수 없어요."})
                else:
                    slug = addresses.allocate(db, data["title"])
                public = db.execute("SELECT content FROM posts WHERE slug=?", (slug,)).fetchone()
                if public:
                    prefix = json.loads(public["content"]).get("permalinkCategory", "posts")
                elif previous:
                    prefix = json.loads(previous["content"]).get("permalinkCategory")
                else:
                    prefix = None
                if publishing and not prefix:
                    prefix = addresses.CATEGORY_PATHS[data["category"]]
                if prefix:
                    data["permalinkCategory"] = prefix
                now = datetime.now(timezone.utc).isoformat()
                data.update(slug=slug, updatedAt=now)
                serialized = json.dumps(data, ensure_ascii=False)
                db.execute("INSERT INTO drafts VALUES (?,?) ON CONFLICT(slug) DO UPDATE SET content=excluded.content", (slug, serialized))
                if publishing:
                    db.execute("INSERT INTO posts VALUES (?,?,?) ON CONFLICT(slug) DO UPDATE SET content=excluded.content", (slug, serialized, now))
                url = addresses.public_url(data) if publishing else addresses.public_url(json.loads(public["content"])) if public else None
            return self.json(200, {"slug": slug, "published": bool(url), "url": url})
        except (ValueError, UnicodeError) as error:
            return self.json(400, {"error": str(error)})
        except sqlite3.Error:
            return self.json(500, {"error": "저장소에 쓰지 못했어요."})


if __name__ == "__main__":
    initialize()
    coding.initialize(DB)
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("KWONYC_PORT", "4191"))), Handler).serve_forever()
