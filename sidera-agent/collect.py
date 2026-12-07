"""Collect candidates for the US pre-market brief using TrendRadar's RSS reader."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from vendor.trendradar.parser import RSSParser


BEIJING = ZoneInfo("Asia/Shanghai")
FEEDS = {
    "PANews": "https://www.panewslab.com/rss.xml?lang=zh&type=NORMAL%2CNEWS",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "SEC": "https://www.sec.gov/news/pressreleases.rss",
    "ECB": "https://www.ecb.europa.eu/rss/press.html",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "NYT Business": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml",
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
}


def fetch(source):
    try:
        return RSSParser(max_summary_length=350).parse_url(FEEDS[source], timeout=12), None
    except Exception as exc:
        return [], str(exc)


def collect(cutoff):
    start = cutoff.replace(hour=0, minute=0, second=0, microsecond=0)
    stories = []
    seen = set()
    sources = {}
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        for source, (items, error) in zip(FEEDS, pool.map(fetch, FEEDS)):
            count = 0
            for item in items:
                if not item.published_at or urlsplit(item.url).scheme not in {"http", "https"}:
                    continue
                stamp = datetime.fromisoformat(item.published_at)
                # Upstream's XML parser serializes feedparser's UTC tuple without an offset.
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=UTC)
                stamp = stamp.astimezone(BEIJING)
                if not start <= stamp <= cutoff:
                    continue
                count += 1
                if item.url in seen:
                    continue
                seen.add(item.url)
                stories.append(dict(source=source, time=stamp.isoformat(), title=item.title,
                                    url=item.url, summary=item.summary))
            sources[source] = {"received": len(items), "in_window": count, "error": error}
    stories.sort(key=lambda story: story["time"], reverse=True)
    return {"cutoff": cutoff.isoformat(), "sources": sources, "stories": stories}


if __name__ == "__main__":
    result = collect(datetime.now(BEIJING))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["stories"] else 1)
