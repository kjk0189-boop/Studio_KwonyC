"""Search and RSS feeds based on the public Blog snapshot."""

import json
import re
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.etree import ElementTree as ET

import addresses


PUBLIC_PAGES = ("/", "/work/", "/about/", "/notes/", "/blog/")
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
RSS_ITEM_LIMIT = 20
RSS_BYTE_LIMIT = 10_000_000
INVALID_XML_TEXT = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def serialize(root):
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def add_text(parent, tag, value):
    ET.SubElement(parent, tag).text = INVALID_XML_TEXT.sub("", value)


def sitemap(db, origin):
    origin = origin.rstrip("/")
    root = ET.Element("urlset", {"xmlns": SITEMAP_NAMESPACE})
    paths = (*PUBLIC_PAGES, *(f"/blog/{prefix}/" for prefix in addresses.CATEGORY_PATHS.values()))
    for path in paths:
        add_text(ET.SubElement(root, "url"), "loc", origin + path)

    for record in db.execute(
        "SELECT slug, json_extract(content, '$.permalinkCategory') AS prefix, published "
        "FROM posts ORDER BY published DESC, slug"
    ):
        post = {"slug": record["slug"], "permalinkCategory": record["prefix"] or "posts"}
        entry = ET.SubElement(root, "url")
        add_text(entry, "loc", origin + addresses.public_url(post))
        add_text(entry, "lastmod", record["published"])
    return serialize(root)


def rss(db, origin, render_body):
    origin = origin.rstrip("/")
    root = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(root, "channel")
    add_text(channel, "title", "Studio KWONYC Blog")
    add_text(channel, "link", origin + "/blog/")
    add_text(channel, "description", "Studio KWONYC의 학습 기록과 일상")
    add_text(channel, "language", "ko")

    byte_count = len(serialize(root))
    for record in db.execute("SELECT content, published FROM posts ORDER BY published DESC, slug LIMIT ?", (RSS_ITEM_LIMIT,)):
        post = json.loads(record["content"])
        location = origin + addresses.public_url(post)
        published = datetime.fromisoformat(record["published"].replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        item = ET.Element("item")
        add_text(item, "title", post["title"])
        add_text(item, "link", location)
        add_text(item, "guid", location)
        add_text(item, "pubDate", format_datetime(published.astimezone(timezone.utc), usegmt=True))
        add_text(item, "description", render_body(post["body"], post["slug"], post["images"], media_origin=origin))

        # Leave out items that do not fit as a whole.
        item_size = len(ET.tostring(item, encoding="utf-8"))
        if byte_count + item_size < RSS_BYTE_LIMIT:
            channel.append(item)
            byte_count += item_size
    return serialize(root)
