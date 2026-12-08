import asyncio
from datetime import UTC, datetime, timedelta
from math import isfinite
from urllib.parse import quote

import httpx

from app.providers.market.calendar import NY, trading_session


async def chart(client, symbol, interval, span):
    last_error = None
    for host in ("query1", "query2"):
        try:
            response = await client.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}",
                                        params={"interval": interval, "range": span, "includePrePost": str(interval == "1m").lower()})
            response.raise_for_status()
            result = response.json()["chart"]["result"][0]
            if result["meta"]["symbol"].upper() != symbol.upper():
                raise ValueError("报价代码不匹配")
            return result
        except (httpx.HTTPError, KeyError, TypeError, IndexError, ValueError) as exc:
            last_error = exc
    raise ValueError(f"Yahoo Finance 无可用行情: {last_error}")


def current_quote(symbol, result, now):
    session = trading_session(now)
    rows = []
    meta = result["meta"]
    candidates = [(meta.get(k + "Time"), meta.get(k + "Price")) for k in
                  ("regularMarket", "preMarket", "postMarket", "overnightMarket")]
    bars = result.get("indicators", {}).get("quote") or [{}]
    candidates.extend(zip(result.get("timestamp") or [], bars[0].get("close") or []))
    for ts, price in candidates:
        if ts is None or price is None or not isfinite(price) or price <= 0:
            continue
        instant = datetime.fromtimestamp(ts, UTC)
        if session != "休市" and now - timedelta(minutes=30) <= instant <= now and trading_session(instant) == session:
            rows.append((instant, price))
    if not rows:
        return dict(symbol=symbol, session=session, price=None, quoted_at=None, source="Yahoo Finance")
    at, value = max(rows, key=lambda row: row[0])
    return dict(symbol=symbol, session=session, price=value, quoted_at=at, source="Yahoo Finance")


async def latest(client, symbol, now):
    session = trading_session(now)
    empty = dict(symbol=symbol, session=session, price=None, quoted_at=None, source=None)
    if session == "休市":
        return empty
    yahoo, rh = await asyncio.gather(
        chart(client, symbol, "1m", "1d"),
        client.get(f"https://api.robinhood.com/marketdata/quotes/{quote(symbol, safe='')}/", params={"include_all_sessions":"true"}),
        return_exceptions=True,
    )
    candidates = []
    if isinstance(yahoo, dict):
        row = current_quote(symbol, yahoo, now)
        if row["price"] is not None:
            candidates.append(row)
    if isinstance(rh, httpx.Response) and rh.is_success:
        try:
            data = rh.json()
            field = "last_trade" if session == "常规盘" else "last_non_reg_trade"
            at = datetime.fromisoformat(data["venue_" + field + "_time"])
            price = float(data[field + "_price"])
            if (data["symbol"] == symbol and at.tzinfo and isfinite(price) and price > 0
                    and now - timedelta(minutes=30) <= at <= now and trading_session(at) == session):
                candidates.append(dict(symbol=symbol, session=session, price=price, quoted_at=at, source="Robinhood"))
        except (KeyError, TypeError, ValueError):
            pass
    return max(candidates, key=lambda row: row["quoted_at"]) if candidates else empty


async def history(client, symbol, span):
    data = await chart(client, symbol, "1d", span)
    indicators = data.get("indicators", {})
    bars = (indicators.get("quote") or [{}])[0]
    adjusted = (indicators.get("adjclose") or [{}])[0].get("adjclose", [])
    results = []
    for i, stamp in enumerate(data.get("timestamp") or []):
        bar = {k: v[i] for k, v in bars.items() if isinstance(v, list) and i < len(v)}
        if bar.get("close") is not None:
            results.append(dict(date=datetime.fromtimestamp(stamp, NY).date(), **bar,
                                adjusted_close=adjusted[i] if i < len(adjusted) else None))
    return results
