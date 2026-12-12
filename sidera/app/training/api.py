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
from .voice import MAX_BYTES, transcribe

router = APIRouter(prefix="/api/train", dependencies=[Depends(local_request)])


class Label(BaseModel):
    news_item_id: int
    perspective: View = "美股"
    label: Literal["有用", "没用", "应该排更前"]
    rating: int = Field(ge=1, le=5)
    impact_correct: bool | None = None
    voice_reason: bool | None = None
    transcript: str = Field(default="", max_length=4000)


@router.get("/queue")
def get_queue(request: Request, mixed: bool = False, perspective: View = "美股", limit: int = Query(20, ge=1, le=100),
              draft_id: int | None = Query(None, ge=1)):
    with Session(request.app.state.engine) as db:
        return mixed_queue(db, limit, draft_id, perspective) if mixed else queue(db, limit, perspective)


@router.post("/label")
def submit(request: Request, label: Label):
    with Session(request.app.state.engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        item = db.get(NewsItem, label.news_item_id)
        if item is None:
            raise HTTPException(404, "候选新闻不存在")
        row = db.exec(select(Feedback).where(Feedback.news_item_id == item.id, Feedback.perspective == label.perspective)).first()
        if row is None:
            db.add(Feedback(**label.model_dump(), event_id=item.cluster_id, created_at=datetime.now(UTC)))
        else:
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


@router.get("/history")
def history(request: Request, offset: int = Query(0, ge=0), query: str = Query("", max_length=200)):
    with Session(request.app.state.engine) as db:
        statement = (select(Feedback, NewsItem, Source.name)
                     .join(NewsItem, Feedback.news_item_id == NewsItem.id)
                     .join(Source, NewsItem.source_id == Source.id))
        if query.strip():
            statement = statement.where(NewsItem.title.contains(query.strip(), autoescape=True))
        rows = db.exec(statement.order_by(Feedback.created_at.desc(), Feedback.id.desc())
                       .offset(offset).limit(21)).all()
        return {"more": len(rows) > 20, "items": [
            dict(id=f.id, title=n.title, summary=n.summary, url=n.url, source=source,
                 created_at=f.created_at, perspective=f.perspective, label=f.label,
                 rating=f.rating, impact_correct=f.impact_correct, transcript=f.transcript)
            for f, n, source in rows[:20]
        ]}


@router.get("/export")
def export(request: Request, perspective: View = "美股"):
    with Session(request.app.state.engine) as db:
        rows = db.exec(select(Feedback, NewsItem, Source.name, TrainingScore)
                       .join(NewsItem, Feedback.news_item_id == NewsItem.id).join(Source, NewsItem.source_id == Source.id)
                       .outerjoin(TrainingScore, (TrainingScore.news_item_id == NewsItem.id) & (TrainingScore.perspective == Feedback.perspective))
                       .where(Feedback.perspective == perspective).order_by(Feedback.id))
        return [dict(**f.model_dump(exclude={"audio_path"}), title=n.title, markets=n.markets, summary=n.summary, source=s, url=n.url,
                     published_at=n.published_at, symbols=n.symbols, prediction=score.model_dump() if score else None)
                for f,n,s,score in rows]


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
