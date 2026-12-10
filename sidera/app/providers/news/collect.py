import argparse
import asyncio
import time
from datetime import UTC, datetime

import yaml
import httpx
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, select

from app.db.connection import ROOT, database_path, engine_for
from app.markets import classify
from app.db.models import NewsItem, Source, SourceHealth
from app.providers.market.calendar import report_start
from app.providers.news.common import sources
from app.providers.news.feeds import requests_for


async def measure(name, channel, request, start, end):
    tick = time.monotonic()
    try:
        batch = await request
        stories = [s for s in batch if s.title and start <= s.time <= end]
        error = None
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
        stories = []
        error = f"{channel}: {type(exc).__name__} {exc}".strip()
    return name, channel, stories, error, round((time.monotonic() - tick) * 1000)


async def collect(engine, start, end, search=None):
    registry = sources()
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (compatible; Sidera/1.0)"}) as client:
        jobs = list(requests_for(client, registry, start))
        from app.providers.news.discovery import discover, search_feed
        topics = yaml.safe_load((ROOT / "config/discovery.yaml").read_text())
        if search:
            topics["手动搜索"] = search
        for topic, query in topics.items():
            entries = asyncio.create_task(search_feed(client, query))
            jobs.extend((name, "google/" + topic, discover(client, name, cfg, entries, start))
                        for name, cfg in registry.items())
        batches = await asyncio.gather(*(measure(n, c, req, start, end) for n, c, req in jobs))
    return store_batches(engine, registry, batches)


def store_batches(engine, registry, batches):
    now = datetime.now(UTC)
    counts = {}
    with Session(engine) as session, session.begin():
        for name, cfg in registry.items():
            attrs = dict(name=name, url=cfg["url"], language=cfg["language"], kind=cfg["adapter"],
                         origin="转载" if cfg["adapter"] == "tradingview" else "首发", format="快讯", enabled=True)
            session.exec(insert(Source).values(**attrs).on_conflict_do_update(index_elements=["name"], set_=attrs))
        ids = {s.name: s.id for s in session.exec(select(Source))}
        for name, channel, stories, error, elapsed in batches:
            session.add(SourceHealth(source_id=ids[name], fetched_at=now, success=error is None,
                                     count=len(stories), elapsed_ms=elapsed, error=error))
            counts[f"{name}/{channel}"] = error or len(stories)
            for s in stories:
                row = dict(source_id=ids[s.publisher], url=s.url, title=s.title, summary=s.summary, markets=classify(s.title,s.summary,channel), published_at=s.time,
                           fetched_at=now, language=s.language or registry[s.publisher]["language"], symbols=[])
                session.exec(insert(NewsItem).values(**row).on_conflict_do_update(
                    index_elements=["source_id", "url"], set_={k:row[k] for k in ("title","summary","published_at","language","markets") if k != "markets" or row[k] != ["全球"]}))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", type=datetime.fromisoformat, default=datetime.now(UTC))
    parser.add_argument("--search", help="额外检索白名单出版商原文")
    args = parser.parse_args()
    print(asyncio.run(collect(engine_for(database_path()), report_start(args.end), args.end, args.search)))
