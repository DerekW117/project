"""Google discovers links. Only publisher pages with original timestamps qualify."""
from datetime import UTC, datetime
from html.parser import HTMLParser

import feedparser

from app.providers.news.common import Story, allowed, read


class ArticleMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "meta":
            self.values[data.get("property") or data.get("name")] = data.get("content")


async def search_feed(client, query):
    feed = await read(client, "https://news.google.com/rss/search", q=query,
                      hl="zh-CN", gl="CN", ceid="CN:zh-Hans")
    parsed = feedparser.parse(feed.content)
    if parsed.bozo and not parsed.entries:
        raise ValueError("Google RSS 无法解析")
    return parsed.entries


async def discover(client, name, cfg, entries_task, start):
    domain = cfg["domain"]
    rows = []
    for entry in await entries_task:
        # Old index entries need no network request. Admission still requires publisher metadata.
        stamp = entry.get("published_parsed")
        if start and stamp and datetime(*stamp[:6], tzinfo=UTC) < start:
            continue
        url = entry.get("link", "")
        if not allowed(entry.get("source", {}).get("href", ""), domain):
            continue
        if not allowed(url, domain):
            if not allowed(url, "news.google.com"):
                continue
            redirect = await client.get(url, follow_redirects=False)
            url = redirect.headers.get("location", "")
        if not allowed(url, domain):
            continue
        article = await client.get(url, follow_redirects=False)
        if article.status_code != 200:
            continue
        meta = ArticleMetadata()
        meta.feed(article.text)
        values = meta.values
        if values.get("article:published_time") and values.get("og:title"):
            published = datetime.fromisoformat(values["article:published_time"])
            if published.tzinfo:
                rows.append(Story(name, values["og:title"], url, published))
    return rows
