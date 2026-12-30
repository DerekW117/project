import asyncio
import subprocess
from datetime import UTC, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, text
from sqlmodel import Session, select

from app.db.models import Feedback, NewsItem, Source, TrainingScore
from app.providers.llm.api import local_request
from app.providers.llm.storage import BJ, today
from .milestone import TARGET
from app.markets import View
from .scoring import queue, mixed_queue
from .synthesis import bundles
from .voice import MAX_BYTES, transcribe

router = APIRouter(prefix="/api/train", dependencies=[Depends(local_request)])


class Label(BaseModel):
    news_item_id: int
    perspective: View = "美股"
    label: Literal["有用", "没用", "应该排更前"]
    rating: int = Field(ge=1, le=5)
    impact_correct: bool | None = None
    voice_reason: bool | None = None
    provenance: Literal["derek","codex_draft","unknown"] = "unknown"
    transcript: str = Field(default="", max_length=4000)


@router.get("/queue")
def get_queue(request: Request, mixed: bool = False, perspective: View = "美股", limit: int = Query(20, ge=1, le=100),
              draft_id: int | None = Query(None, ge=1)):
    with Session(request.app.state.engine) as db:
        if not mixed:
            return queue(db, limit, perspective)
        events = bundles(db)
        if not events:
            return mixed_queue(db, limit, draft_id, perspective)
        covered = {r["id"] for b in events for r in b["reports"]}
        done = set(db.exec(select(Feedback.news_item_id).where(Feedback.perspective=="美股")))
        cards = [dict(**b, markets=["美股"], preferred="美股", perspective="美股",
                      bucket="综合训练", options={"美股":dict(importance=b["importance"], impact=b["impact"])})
                 for b in events if b["id"] not in done]
        regular = mixed_queue(db, limit, draft_id, perspective)
        cards.extend(x for x in regular if x["id"] not in covered)
        if draft_id:
            cards.sort(key=lambda x:x["id"]!=draft_id)
        return cards[:limit]


@router.post("/label")
def submit(request: Request, label: Label):
    with Session(request.app.state.engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        item = db.get(NewsItem, label.news_item_id)
        if item is None:
            raise HTTPException(404, "候选新闻不存在")
        if label.perspective=="美股" and any(b["id"]==item.id for b in bundles(db)):
            if label.transcript.strip() and not label.transcript.startswith("【综合反馈"):
                label.transcript = "【综合反馈】" + label.transcript.strip()
        row = db.exec(select(Feedback).where(Feedback.news_item_id == item.id, Feedback.perspective == label.perspective)).first()
        if "codex" in label.transcript.casefold() or "代标" in label.transcript:
            label.provenance="codex_draft"
        if row is None:
            db.add(Feedback(**label.model_dump(), event_id=item.cluster_id, created_at=datetime.now(UTC)))
        else:
            if row.provenance=="codex_draft" and label.provenance!="codex_draft":
                label.provenance="codex_draft"
            for key, val in label.model_dump().items():
                setattr(row, key, val)
        db.commit()
    return {"ok": True}


@router.get("/stats")
def stats(request: Request, perspective: View = "美股"):
    with Session(request.app.state.engine) as db:
        start = datetime.combine(today(), time.min, BJ)
        count = func.count(Feedback.id)
        counts = {name: 0 for name in ("有用", "没用", "应该排更前")}
        has_reason = func.length(func.trim(Feedback.transcript, " \t\r\n　")) > 0
        groups = db.exec(select(
            Feedback.label, count, count.filter(Feedback.created_at >= start),
            count.filter(has_reason), count.filter(has_reason, Feedback.voice_reason.is_(True)),
            count.filter(has_reason, Feedback.voice_reason.is_(None)),
        ).where(Feedback.perspective == perspective).group_by(Feedback.label))
        total = daily = reasons = voice = unknown = 0
        for name, n, day_count, reason_count, voice_count, unknown_count in groups:
            counts[name] = n
            total += n
            daily += day_count
            reasons += reason_count
            voice += voice_count
            unknown += unknown_count
        return dict(today=daily, total=total, remaining=max(0, TARGET-total), ready=total >= TARGET,
                    counts=counts, reasons=reasons, voice=voice, unknown_origin=unknown,
                    need_negative=counts["没用"] * 4 < total, need_reason=reasons * 100 < total * 15)


@router.post("/history/{item_id}/confirm")
def confirm_draft(request: Request,item_id:int):
    with Session(request.app.state.engine) as db,db.begin():
        row=db.get(Feedback,item_id)
        if not row or row.provenance!="codex_draft":
            raise HTTPException(409,"仅可逐条确认代标草稿")
        row.provenance="codex_confirmed"
        db.add(row)
        return {"provenance":row.provenance}


@router.get("/history")
def history(request: Request, offset: int = Query(0, ge=0), query: str = Query("", max_length=200)):
    with Session(request.app.state.engine) as db:
        merged = {b["id"]:b for b in bundles(db)}
        statement = (select(Feedback, NewsItem, Source.name)
                     .join(NewsItem, Feedback.news_item_id == NewsItem.id)
                     .join(Source, NewsItem.source_id == Source.id))
        if query.strip():
            matches = [key for key,b in merged.items() if query.strip().lower() in b["title"].lower()]
            statement = statement.where(NewsItem.title.contains(query.strip(), autoescape=True) | NewsItem.id.in_(matches))
        rows = db.exec(statement.order_by(Feedback.created_at.desc(), Feedback.id.desc())
                       .offset(offset).limit(21)).all()
        return {"more": len(rows) > 20, "items": [
            dict(id=f.id, provenance=f.provenance, title=b.get("title",n.title), summary=b.get("summary",n.summary), url=n.url, source=source,
                 created_at=f.created_at, perspective=f.perspective, label=f.label,
                 rating=f.rating, impact_correct=f.impact_correct, transcript=f.transcript)
            for f, n, source in rows[:20]
            for b in [merged.get(n.id,{}) if f.perspective=="美股" else {}]
        ]}


@router.get("/export")
def export(request: Request, perspective: View = "美股"):
    with Session(request.app.state.engine) as db:
        rows = db.exec(select(Feedback, NewsItem, Source.name, TrainingScore)
                       .join(NewsItem, Feedback.news_item_id == NewsItem.id).join(Source, NewsItem.source_id == Source.id)
                       .outerjoin(TrainingScore, (TrainingScore.news_item_id == NewsItem.id) & (TrainingScore.perspective == Feedback.perspective))
                       .where(Feedback.perspective == perspective).order_by(Feedback.id))
        merged = {b["id"]:b for b in bundles(db)} if perspective=="美股" else {}
        return [dict(**f.model_dump(exclude={"audio_path"}), title=b.get("title",n.title), markets=n.markets, summary=b.get("summary",n.summary), source=s, url=n.url,
                     published_at=n.published_at, symbols=n.symbols, prediction=b or (score.model_dump() if score else None))
                for f,n,s,score in rows for b in [merged.get(n.id) or {}]]


@router.post("/voice")
async def voice(request: Request):
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "每段语音限 90 秒")
        buf.extend(chunk)
    try:
        transcript = await asyncio.to_thread(transcribe, bytes(buf))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "本机 whisper.cpp 转写失败，请检查安装或输入文字") from exc
    return {"text": transcript}


@router.get("/availability")
def availability(request: Request):
    from app.providers.llm.storage import value
    with Session(request.app.state.engine) as db:
        active = value(db, "task.news_score", "deepseek")
    return {"paused":active=="deepseek" and request.app.state.gateway.paused("deepseek")}


@router.post("/curate")
async def refresh_shortlist(request: Request, manual: bool = False):
    from .selection import curate
    from app.providers.llm.gateway import ModelFailure
    from app.providers.llm.storage import BudgetExceeded
    try:
        message = await curate(request.app.state.engine, request.app.state.gateway, manual)
    except (ModelFailure, BudgetExceeded, ValueError):
        message = "本轮选题未完成，保留原队列"
    return {"message":message}
