from datetime import datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import exchange_calendars as xcals

NY = ZoneInfo("America/New_York")
BJ = ZoneInfo("Asia/Shanghai")


@lru_cache
def exchange():
    return xcals.get_calendar("XNYS")


def report_start(now: datetime, intraday: bool = False) -> datetime:
    if now.tzinfo is None:
        raise ValueError("A timezone-aware cutoff is required")
    local = now.astimezone(BJ)
    if intraday:
        return datetime.combine(local.date(), time(9), BJ)
    if local.weekday() != 0:
        return local - timedelta(days=1)
    friday = local.date() - timedelta(days=3)
    session = exchange().date_to_session(friday, direction="previous")
    return exchange().session_close(session).to_pydatetime().astimezone(BJ)


def trading_session(instant: datetime) -> str:
    local = instant.astimezone(NY)
    day = local.date()
    hour = local.hour
    if hour >= 20 or hour < 4:
        next_day = day + timedelta(days=1) if hour >= 20 else day
        return "夜盘" if exchange().is_session(next_day) else "休市"
    if not exchange().is_session(day):
        return "休市"
    if local < exchange().session_open(day):
        return "盘前"
    close = exchange().session_close(day)
    if local < close:
        return "常规盘"
    return "盘后" if local < close + timedelta(hours=4) else "休市"
