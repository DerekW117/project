import asyncio
import re
from datetime import UTC, datetime
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import Session, select

from app.db.models import Source, SourceHealth
from app.providers.market.yahoo import history, latest

router = APIRouter(prefix="/api")
SYMBOL = re.compile(r"[A-Z0-9^][A-Z0-9.^=\-]{0,19}")


@router.get("/sources/health")
def health(request: Request):
    with Session(request.app.state.engine) as db:
        items = []
        for source in db.exec(select(Source).order_by(Source.name)):
            sample = db.exec(select(SourceHealth).where(SourceHealth.source_id == source.id)
                             .order_by(SourceHealth.fetched_at.desc(), SourceHealth.id.desc()).limit(10)).all()
            items.append({"source":source.name, "recent":sample})
        return items


@router.get("/quotes")
async def quotes(symbols: str):
    tickers = list(dict.fromkeys(s.strip().upper() for s in symbols.split(",")))
    if not all(SYMBOL.fullmatch(s) for s in tickers):
        raise HTTPException(422, "无效的股票代码")
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent":"Mozilla/5.0"}) as client:
        now = datetime.now(UTC)
        return await asyncio.gather(*(latest(client, symbol, now) for symbol in tickers))


@router.get("/history/{symbol}")
async def daily_history(symbol: str, span: Literal["5d","1mo","3mo","6mo","1y","2y","5y","10y","ytd","max"] = Query("1mo", alias="range")):
    symbol = symbol.upper()
    if not SYMBOL.fullmatch(symbol):
        raise HTTPException(422, "无效的股票代码")
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent":"Mozilla/5.0"}) as client:
        try:
            return {"symbol": symbol, "bars": await history(client, symbol, span)}
        except ValueError as exc:
            raise HTTPException(502, str(exc)) from exc
