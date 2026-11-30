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
import management

ROOT = Path(__file__).resolve().parent
SITE = Path(os.environ.get("KWONYC_SITE", ROOT.parent / "site"))
DB = Path(os.environ.get("KWONYC_DB", ROOT / "blog.sqlite3"))
ORIGIN = os.environ.get("KWONYC_ORIGIN", "https://studiokwonyc.com")
CATEGORIES = {"camp": "SK 네트웍스 Family AI 캠프 39기", "life": "일상"}
IMAGE = re.compile(r"!\[([^\]]*)\]\((attachment-[a-z0-9-]+)\)")
MAX_REQUEST = 12 * 1024 * 1024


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
    parts = re.split(r"(\x60[^\x60]+\x60|\*\*[^*]+\*\*|\[[^\]]+\]\(https?://[^\s)]+\))", text)
    result = []
    for part in parts:
        link = re.fullmatch(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", part)
        if link:
            label, url = link.groups()
            result.append(f'<a href="{html.escape(url)}" rel="noopener noreferrer">{html.escape(label)}</a>')
        elif len(part) > 2 and part.startswith("**") and part.endswith("**"):
            result.append(f"<strong>{html.escape(part[2:-2])}</strong>")
        elif len(part) > 2 and part.startswith(chr(96)) and part.endswith(chr(96)):
            result.append(f"<code>{html.escape(part[1:-1])}</code>")
        else:
            result.append(html.escape(part))
    return "".join(result)


def render(body, slug, images):
    blocks, paragraph, bullets = [], [], []
    code = None

    def flush():
        if paragraph:
            blocks.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()
        if bullets:
            blocks.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in bullets) + "</ul>")
            bullets.clear()

    for line in body.splitlines():
        if line.strip().startswith(chr(96) * 3):
            flush()
            if code is None:
                code = []
            else:
                blocks.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        bullet = re.match(r"^\s*[-*]\s+(.+)", line)
        if bullet:
            if paragraph:
                flush()
            bullets.append(bullet[1])
            continue
        if bullets:
            flush()
        heading = re.match(r"^(#{1,5})\s+(.+)", line)
        image = IMAGE.fullmatch(line.strip())
        if heading or image or line.startswith(">") or not line.strip():
            flush()
            if heading:
                level = len(heading[1]) + 1
                blocks.append(f"<h{level}>{inline(heading[2])}</h{level}>")
            elif image and image[2] in images:
                blocks.append(f'<img src="/blog/media/{quote(slug)}/{image[2]}" alt="{html.escape(image[1])}" loading="lazy">')
            elif line.startswith(">"):
                blocks.append(f"<blockquote>{inline(line[1:].strip())}</blockquote>")
        else:
            paragraph.append(line)
    flush()
    if code is not None:
        blocks.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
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
                    self.send_response(303)
                    self.send_header("Location", "/admin/login/")
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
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
        if self.private_page(path):
            return
        with closing(connect()) as db:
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
                slug = article[2] if article else media[1]
                record = db.execute("SELECT content, published FROM posts WHERE slug=?", (slug,)).fetchone() if addresses.is_slug(slug) else None
                if record:
                    post = json.loads(record["content"])
                    if media and media[2] in post["images"]:
                        mime, data = picture(post["images"][media[2]])
                        return self.respond(200, data, mime)
                    if article and article[1] == "posts" and post.get("permalinkCategory", "posts") != "posts":
                        self.send_response(308)
                        self.send_header("Location", addresses.public_url(post))
                        self.end_headers()
                        return
                    if article and (article[1] == "posts" or article[1] == post.get("permalinkCategory")):
                        self.track(db, addresses.public_url(post), signed_in)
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
        actions = ("/admin/api/save", "/admin/api/publish", "/admin/api/unpublish", "/admin/api/login", "/admin/api/logout", "/admin/api/password")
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
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("KWONYC_PORT", "4191"))), Handler).serve_forever()