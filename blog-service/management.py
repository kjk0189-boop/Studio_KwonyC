"""HTML for the private Studio KWONYC workspace."""
import html
from urllib.parse import quote


MENU = {
    "/admin/": "대시보드",
    "/admin/posts/": "글 관리",
    "/admin/write/": "새 글 쓰기",
    "/admin/traffic/": "트래픽",
    "/admin/settings/": "개인 설정",
}


def nav(path):
    links = "".join(
        f'<a href="{url}"{" aria-current=" + chr(34) + "page" + chr(34) if path == url else ""}>{label}</a>'
        for url, label in MENU.items()
    )
    return (
        '<aside class="admin-navigation"><a class="admin-wordmark" href="/admin/">Studio KWONYC'
        '<span>관리자</span></a><nav aria-label="관리자 메뉴">' + links + '<a href="/coding/">코딩 연습</a>' +
        '</nav><a class="admin-public" href="/blog/">공개 Blog ↗</a></aside>'
    )


def frame(page, path):
    return page.replace("<body>", '<body><div class="admin-frame">' + nav(path), 1).replace("</body>", "</div></body>", 1)


def table(posts):
    if not posts:
        return '<p class="admin-empty">아직 이 목록에 글이 없어요.</p>'
    rows = []
    for post in posts:
        slug = quote(post["slug"])
        status = "발행" if post["published"] else "초안"
        public = f'<a href="{html.escape(post["url"])}">공개 글 ↗</a>' if post["published"] else ""
        rows.append(
            f'<tr><td><strong>{html.escape(post["title"])}</strong></td>'
            f'<td>{html.escape(post["categoryLabel"])}</td><td><span class="post-status">{status}</span></td>'
            f'<td><a href="/admin/write/?post={slug}">편집</a> {public}</td></tr>'
        )
    return '<div class="admin-table-scroll"><table class="admin-posts"><thead><tr><th>제목</th><th>카테고리</th><th>상태</th><th>작업</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"


def render(path, posts, stats, status):
    title = MENU[path]
    action = '<a class="admin-primary" href="/admin/write/">새 글 쓰기</a>'
    if path == "/admin/":
        published = sum(post["published"] for post in posts)
        totals = [(len(posts) - published, "초안"), (published, "발행 글"), (sum(stats["days"].values()), "최근 7일 Blog 조회")]
        cards = "".join(f'<div class="metric"><span>{label}</span><strong>{number:,}</strong></div>' for number, label in totals)
        content = '<div class="admin-metrics">' + cards + '</div><section class="admin-card"><h2>최근 작업한 글</h2>' + table(posts[:5]) + '</section>'
    elif path == "/admin/posts/":
        filters = "".join(
            f'<a href="?status={key}"{" aria-current=" + chr(34) + "true" + chr(34) if status == key else ""}>{label}</a>'
            for key, label in [("all", "전체"), ("draft", "초안"), ("published", "발행")]
        )
        selected = [post for post in posts if status == "all" or post["published"] == (status == "published")]
        content = '<nav class="admin-filters" aria-label="글 상태">' + filters + '</nav><section class="admin-card">' + table(selected) + '</section>'
    else:
        action = ""
        daily = "".join(f'<tr><td>{day}</td><td>{views:,}</td></tr>' for day, views in stats["days"].items())
        counts = dict(stats["posts"])
        totals = [
            (post["title"], sum(counts.get(url, 0) for url in {post["url"], post["previousUrl"]}))
            for post in posts if post["published"]
        ]
        ranking = "".join(
            f'<tr><td>{html.escape(title)}</td><td>{views:,}</td></tr>'
            for title, views in sorted(totals, key=lambda item: item[1], reverse=True) if views
        ) or '<tr><td colspan="2">집계된 공개 글 조회가 없어요.</td></tr>'
        content = (
            '<p>한국 시간 기준 최근 7일 공개 Blog 조회예요. 로그인한 관리자와 고유 방문자 구분은 별도로 집계하지 않아요.</p>'
            '<div class="admin-metrics traffic-grid"><section class="admin-card"><h2>날짜별 조회</h2><table class="admin-posts">'
            '<thead><tr><th>날짜</th><th>조회</th></tr></thead><tbody>' + daily + '</tbody></table></section>'
            '<section class="admin-card"><h2>글별 조회</h2><table class="admin-posts"><thead><tr><th>글 제목</th><th>조회</th></tr></thead><tbody>'
            + ranking + '</tbody></table></section></div>'
        ).replace("로그인한 관리자와 고유 방문자 구분은 별도로 집계하지 않아요.", "로그인한 관리자 조회는 제외하며, 고유 방문자 수는 표시하지 않아요.")
    return frame(
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title} · Studio KWONYC</title><link rel="stylesheet" href="/fonts.css"><link rel="stylesheet" href="/admin/editor.css"></head>'
        f'<body><main class="admin-shell"><header class="dashboard-heading"><h1>{title}</h1>{action}</header>{content}</main></body></html>',
        path,
    )
