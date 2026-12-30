import asyncio
import json
import logging
from datetime import UTC, datetime, time, timedelta

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlmodel import Session, select

from app.db.models import Feedback, NewsItem
from app.obsidian import preferences, publish
from app.providers.llm.storage import BJ, save, value
from app.providers.news.collect import collect, store_batches, measure
from app.providers.news.common import sources
from app.providers.news.wallstreet import lives
from .milestone import notify_ready
from app.providers.llm.meter import peak
from .scoring import score_batch


async def poll(engine,gateway):
    now = datetime.now(UTC)
    await collect(engine, now - timedelta(hours=2), now)
    # The approval for historical replay does not start paid live monitoring.
    with Session(engine) as db:
        if value(db,"breaking.live","off")!="on":
            return
    from app.alerts import scan
    await scan(engine,gateway)


async def backfill(engine):
    registry = sources()
    name = "华尔街见闻"
    now = datetime.now(UTC)
    floor = now - timedelta(weeks=3)
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        for channel in registry[name]["channels"]:
            key = "backfill." + channel
            with Session(engine) as db:
                end = datetime.fromisoformat(value(db, key, now.isoformat()))
            while end > floor:
                start = max(floor, end - timedelta(days=1))
                batch = await measure(name, channel, lives(client, name, registry[name], channel, start, end),
                                      start, end)
                store_batches(engine, registry, [batch])
                if batch[3]:
                    break
                with Session(engine) as db, db.begin():
                    save(db, key, start.isoformat())
                end = start
                await asyncio.sleep(.25)


async def weekly(engine, gateway):
    with Session(engine) as db:
        prefs = preferences(db)
        if not prefs["enabled"]:
            return
        current = datetime.now(BJ).date()
        monday = current - timedelta(days=current.weekday())
        cutoff = datetime.combine(monday, time.min, BJ)
        rows = db.exec(select(Feedback, NewsItem.title).join(NewsItem, Feedback.news_item_id == NewsItem.id)
                       .where(Feedback.created_at < cutoff, Feedback.transcript != "")
                       .order_by(Feedback.created_at)).all()
        weeks = {}
        for row, title in rows:
            day = row.created_at.astimezone(BJ).date()
            week = (day - timedelta(days=day.weekday())).isoformat()
            if not value(db, "weekly." + week, ""):
                weeks.setdefault(week, []).append([row.perspective, title, row.rating, row.label, row.transcript[:800]])
    for week, notes in weeks.items():
        parts = []
        for offset in range(0, len(notes), 16):
            result = await gateway.run("digest", "分美股和中国市场两个视角，根据以下标注理由用中文归纳可供用户审核的评分标准修改建议，说明依据。\n"
                                       + json.dumps(notes[offset:offset+16], ensure_ascii=False))
            parts.append(result["text"])
        publish(prefs["path"], f"训练/{week}.md", f"# {week} 起一周的训练反馈\n\n"
                + f"共 {len(notes)} 条理由。以下建议待审核。\n\n" + "\n\n".join(parts) + "\n")
        with Session(engine) as db, db.begin():
            save(db, "weekly." + week, "published")


async def deferred_weekly(engine, gateway):
    if not peak(datetime.now(UTC)):
        await weekly(engine, gateway)


def schedule(engine, gateway):
    scheduler = AsyncIOScheduler(timezone=BJ, job_defaults={"coalesce": True, "max_instances": 1,
                                                            "misfire_grace_time": None})
    now = datetime.now(UTC)
    for name, fn, args, minutes, delay in [
        ("collect", poll, [engine,gateway], 12, 3), ("wallstreet_backfill", backfill, [engine], 60, 12),
        ("training_scores_us", score_batch, [engine, gateway, "美股"], 5, 2),
        ("training_scores_cn", score_batch, [engine, gateway, "中国市场"], 5, 30),
        ("training_milestone", notify_ready, [engine, "美股"], 1, 5),
        ("training_milestone_cn", notify_ready, [engine, "中国市场"], 1, 8),
        ("weekly_review", deferred_weekly, [engine, gateway], 60, 15),
    ]:
        scheduler.add_job(fn, "interval", id=name, args=args, minutes=minutes,
                          next_run_time=now + timedelta(seconds=delay))
    scheduler.start()
    for job in scheduler.get_jobs():
        if job.id.startswith("training_scores_"):
            logging.getLogger("uvicorn.error").info("%s interval=%ss", job.id, job.trigger.interval.total_seconds())
    return scheduler
