"""Normalize publisher feeds before any editorial filters are applied."""
import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import yaml

from app.db.connection import ROOT
from app.providers.news.parser import RSSParser


def sources():
    return yaml.safe_load((ROOT / "config/sources.yaml").read_text())


def allowed(url, domain):
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme in ("https", "http") and not parts.username and (host == domain or host.endswith("." + domain))


def clean(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value or "")).split())


@dataclass(frozen=True)
class Story:
    publisher: str
    title: str
    url: str
    time: datetime
    summary: str = ""
    language: str = ""


async def read(client, url, **params):
    r = await client.get(url, params=params or None)
    r.raise_for_status()
    return r


async def rss(client, name, cfg):
    page = await read(client, cfg["url"])
    result = []
    for row in RSSParser().parse(page.text, cfg["url"]):
        if row.published_at and allowed(row.url, cfg["domain"]):
            when = datetime.fromisoformat(row.published_at)
            if when.tzinfo is None:  # feedparser's parsed struct_time is UTC
                when = when.replace(tzinfo=UTC)
            result.append(Story(name, row.title, row.url, when, row.summary or ""))
    return result
