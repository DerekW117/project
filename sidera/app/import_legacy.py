"""Import an export of the four gs-* browser keys and the handoff event sample."""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select

from app.db.connection import database_path, engine_for
from app.markets import classify
from app.db.models import Digest, DigestItem, EventCluster, NewsItem, ResearchNote, Source, Watchlist
from app.providers.market.calendar import report_start
from app.providers.news.common import allowed, sources


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def import_records(db, browser, examples):
    now = datetime.now(UTC)
    registry = sources()
    for sym in browser.get("watch", []):
        if not db.exec(select(Watchlist).where(Watchlist.symbol == sym)).first():
            db.add(Watchlist(symbol=sym, name=sym, position=len(db.exec(select(Watchlist.id)).all()), added_at=now))
    seen = set(db.exec(select(ResearchNote.kind, ResearchNote.content)).all())
    for key in ("notes", "templates", "history"):
        for entry in browser.get(key, []):
            content = encoded(entry) if isinstance(entry, dict) else entry
            if (key, content) not in seen:
                at = datetime.fromisoformat(entry["time"]) if isinstance(entry, dict) and entry.get("time") else now
                db.add(ResearchNote(kind=key, content=content, created_at=at))
                seen.add((key, content))

    def event(n):
        url = n.get("url", "")
        publisher = next((k for k,v in registry.items() if allowed(url, v["domain"])), None)
        if not publisher or not n.get("time") or not n.get("title"):
            return None
        if registry[publisher].get("provider") == "tradingview":
            credited = n.get("source", "").split(" · ")[0]
            if credited not in registry:
                return None
            publisher = credited
        source = db.exec(select(Source).where(Source.name == publisher)).first()
        if source is None:
            cfg = registry[publisher]
            source = Source(name=publisher, kind=cfg["adapter"], url=cfg["url"], language=cfg["language"],
                            origin="首发", format="快讯")
            db.add(source)
            db.flush()
        item = db.exec(select(NewsItem).where(NewsItem.url == url, NewsItem.source_id == source.id)).first()
        if item is None:
            item = NewsItem(source_id=source.id, title=n["title"], markets=classify(n["title"],n.get("summary") or ""), url=url, published_at=datetime.fromisoformat(n["time"]),
                            fetched_at=now, summary=n.get("summary") or "", language=source.language)
            db.add(item)
            db.flush()
        if item.cluster_id is None:
            cluster = EventCluster(representative_id=item.id)
            db.add(cluster)
            db.flush()
            item.cluster_id = cluster.id
            db.add(item)
        return item.cluster_id

    for n in examples:
        event(n)
    for report in browser.get("history", []):
        if not isinstance(report, dict) or not report.get("daily"):
            continue
        end = datetime.fromisoformat(report["time"])
        kind = "legacy_intraday" if "盘前最新" in report.get("question", "") else "legacy_daily"
        if db.exec(select(Digest.id).where(Digest.generated_at == end, Digest.kind == kind)).first():
            continue
        start = datetime.fromisoformat(report["start"]) if report.get("start") else report_start(end, kind == "legacy_intraday")
        digest = Digest(kind=kind, window_start=start, window_end=end, generated_at=end, body=encoded(report))
        db.add(digest)
        db.flush()
        used = set()
        for rank, n in enumerate(report.get("news", []), 1):
            cluster = event(n)
            if cluster is not None and cluster not in used:
                db.add(DigestItem(digest_id=digest.id, event_id=cluster, rank=rank,
                                  section="重点" if rank <= report.get("topCount", 10) else "更多"))
                used.add(cluster)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("browser", type=Path)
    cli.add_argument("--events", type=Path)
    args = cli.parse_args()
    with Session(engine_for(database_path())) as db, db.begin():
        import_records(db, json.loads(args.browser.read_text()), json.loads(args.events.read_text()) if args.events else [])
