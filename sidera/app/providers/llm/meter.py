"""DeepSeek Flash USD per million tokens. See api-docs.deepseek.com/quick_start/pricing."""
from contextvars import ContextVar
from datetime import UTC
from zoneinfo import ZoneInfo

origin = ContextVar("origin", default=None)
BJ = ZoneInfo("Asia/Shanghai")
# Mainland public holiday weekdays, separate from trading session times.
HOLIDAYS = set("""
2026-01-01 2026-01-02 2026-02-16 2026-02-17 2026-02-18 2026-02-19 2026-02-20 2026-02-23
2026-04-06 2026-05-01 2026-05-04 2026-05-05 2026-06-19 2026-09-25
2026-10-01 2026-10-02 2026-10-05 2026-10-06 2026-10-07
2027-01-01 2027-02-05 2027-02-08 2027-02-09 2027-02-10 2027-02-11 2027-02-12
2027-04-05 2027-05-03 2027-05-04 2027-05-05 2027-06-09 2027-09-15
2027-10-01 2027-10-04 2027-10-05 2027-10-06 2027-10-07
""".split())


def peak(at):
    bj = (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(BJ)
    return bj.weekday() < 5 and bj.date().isoformat() not in HOLIDAYS and (
        9 <= bj.hour < 12 or 14 <= bj.hour < 18)


def flash_cost(at, hits, misses, output):
    return (hits * .003 + misses * .15 + output * .60) * (2 if peak(at) else 1) / 1_000_000
