import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from sqlmodel import Session

from app.db.connection import engine_for
from app.db.models import LLMCall, Setting
from app.providers.llm import storage as ledger
from app.providers.llm.gateway import Gateway
from app.training.jobs import schedule


@pytest.fixture
def engine(tmp_path):
    db = engine_for(tmp_path / "ledger.db")
    for table in (Setting, LLMCall):
        table.__table__.create(db)
    yield db
    db.dispose()


def test_intervals(engine):
    async def check():
        scheduler = schedule(engine, None)
        try:
            for market in ("us", "cn"):
                assert scheduler.get_job("training_scores_" + market).trigger.interval.total_seconds() == 300
            assert scheduler.get_job("collect").trigger.interval.total_seconds() == 720
            assert scheduler.get_job("training_shortlist") is None
            for name in ("collect","training_scores_us","training_scores_cn"):
                job=scheduler.get_job(name)
                assert job.coalesce and job.misfire_grace_time is None and job.max_instances==1
        finally:
            scheduler.shutdown(wait=False)
    asyncio.run(check())


def test_concurrent_markets_share_half_and_release_failure(engine, monkeypatch):
    class Late(datetime):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 29, 15, 59, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(ledger, "datetime", Late)
    amount = ledger.cost(ledger.MODELS["deepseek"], 129, 128)
    with Session(engine) as db, db.begin():
        ledger.save(db, "daily_limit", str(amount * 2))
    barrier = Barrier(2)

    def reserve(_):
        barrier.wait()
        try:
            return ledger.reserve(engine, "news_score", "deepseek", "a", 128)
        except ledger.BudgetExceeded:
            return None

    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(reserve, ("美股", "中国市场")))
    assert ids.count(None) == 1
    ledger.finish(engine, next(i for i in ids if i), 1, False, "failed")
    ledger.reserve(engine, "news_score", "deepseek", "a", 128)
    ledger.reserve(engine, "digest", "deepseek", "a", 128)
    with pytest.raises(ledger.BudgetExceeded):
        ledger.reserve(engine, "digest", "deepseek", "a", 128)


def test_beijing_reset_and_global_limit(engine, monkeypatch):
    class Clock(datetime):
        instant = datetime(2026, 12, 29, 15, 59, 59, tzinfo=UTC)

        @classmethod
        def now(cls, tz):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr(ledger, "datetime", Clock)
    amount = ledger.cost(ledger.MODELS["deepseek"], 129, 128)
    with Session(engine) as db, db.begin():
        ledger.save(db, "daily_limit", str(amount * 2))
    ledger.reserve(engine, "news_score", "deepseek", "a", 128)
    with pytest.raises(ledger.BudgetExceeded):
        ledger.reserve(engine, "news_score", "qwen", "a", 128)
    Clock.instant = datetime(2026, 12, 29, 16, tzinfo=UTC)
    with Session(engine) as db:
        assert ledger.usage(db, ledger.today()) == []
    Clock.instant = datetime(2026, 12, 30, 15, 59, tzinfo=UTC)
    ledger.reserve(engine, "digest", "deepseek", "aa", 128)
    with pytest.raises(ledger.BudgetExceeded):
        ledger.reserve(engine, "news_score", "deepseek", "a", 128)
    ledger.reserve(engine, "news_score", "deepseek", "a", 1)


def test_stop_without_fallback(engine, monkeypatch):
    gateway = Gateway(engine)
    calls = []

    async def blocked(provider, *args):
        calls.append(provider)
        raise ledger.BudgetExceeded()

    monkeypatch.setattr(gateway, "attempt", blocked)
    monkeypatch.setattr("app.training.scoring.examples", lambda *_, **kw: "")
    with pytest.raises(ledger.BudgetExceeded):
        asyncio.run(gateway.run("news_score", "test", perspective="中国市场"))
    assert calls == ["deepseek"]


def test_zero_budget_skips_both_queues(engine):
    from app.training.scoring import score_batch
    with Session(engine) as db, db.begin():
        ledger.save(db, "daily_limit", "0")
    # This fixture intentionally has no news tables or gateway.
    for view in ("美股", "中国市场"):
        asyncio.run(score_batch(engine, None, view))


def test_release_carry_and_restart(engine, monkeypatch):
    class Clock(datetime):
        instant = datetime(2026, 12, 29, 0, tzinfo=UTC)  # 08:00 Beijing

        @classmethod
        def now(cls, tz):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr(ledger, "datetime", Clock)
    amount = ledger.cost(ledger.MODELS["deepseek"], 129, 128)
    with Session(engine) as db, db.begin():
        ledger.save(db, "daily_limit", str(amount * 6))
    ledger.reserve(engine, "news_score", "deepseek", "a", 128)
    path = engine.url.database
    engine.dispose()
    from pathlib import Path
    reopened = engine_for(Path(path))
    with pytest.raises(ledger.BudgetExceeded):
        ledger.reserve(reopened, "news_score", "deepseek", "a", 128)
    Clock.instant = datetime(2026, 12, 29, 12, tzinfo=UTC)
    ledger.reserve(reopened, "news_score", "deepseek", "a", 128)
    with pytest.raises(ledger.BudgetExceeded):
        ledger.reserve(reopened, "news_score", "deepseek", "a", 128)
    reopened.dispose()


def test_midnight_allowance():
    for hour, minute, expected in [(0, 0, 0.03125), (11, 30, 0.75), (23, 59, 1.5)]:
        assert ledger.released_budget(datetime(2026, 12, 29, hour, minute, tzinfo=ledger.BJ), 3) == expected


def test_peak_cache_and_offpeak(engine):
    from app.providers.llm.meter import peak,flash_cost
    weekday = datetime(2026,12,29,10,tzinfo=ledger.BJ)
    holiday = datetime(2027,1,1,10,tzinfo=ledger.BJ)
    assert peak(weekday) and not peak(holiday)
    assert flash_cost(weekday,1000,1000,1000)==pytest.approx(.001506)
    assert flash_cost(holiday,1000,1000,1000)==pytest.approx(.000753)
    i=ledger.reserve(engine,"chat","deepseek","test",100)
    ledger.finish(engine,i,100,True,"estimated",(20,4,13),ledger.MODELS["deepseek"])
    with Session(engine) as db:
        row=db.get(LLMCall,i)
        assert (row.cache_hit,row.cache_miss)==(13,7)
        assert row.cost==flash_cost(row.called_at,13,7,4)
