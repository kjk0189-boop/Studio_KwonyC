"""Stable public addresses and automatic identifiers for Blog posts."""
import re
import unicodedata
from urllib.parse import quote

CATEGORY_PATHS = {"camp": "ai-camp", "life": "life"}
SHORT_PATHS = {("ai-camp", "sk-네트웍스-family-ai-캠프-39기-1주차-회고"): "SKN39_1"}
LONG_SLUGS = {(category, short): slug for (category, slug), short in SHORT_PATHS.items()}


def is_slug(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and all(
        part and all(ch.isalnum() for ch in part) for part in value.split("-")
    )


def allocate(db, title):
    base = "-".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", title).lower()))[:70].strip("-") or "post"
    candidate, index = base, 2
    while db.execute("SELECT 1 FROM drafts WHERE slug=? UNION SELECT 1 FROM posts WHERE slug=?", (candidate, candidate)).fetchone():
        candidate = f"{base}-{index}"
        index += 1
    return candidate


def canonical_slug(category, slug):
    return LONG_SLUGS.get((category, slug), slug)


def previous_url(post):
    prefix = post.get("permalinkCategory", "posts")
    return f"/blog/{prefix}/{quote(post['slug'])}/"

def public_url(post):
    prefix, slug = post.get("permalinkCategory", "posts"), post["slug"]
    short = SHORT_PATHS.get((prefix, slug), slug)
    return f"/blog/{prefix}/{quote(short)}/"
