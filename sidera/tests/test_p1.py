from datetime import UTC, datetime, timedelta

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from app.db.connection import ROOT, engine_for
from app.providers.market.calendar import report_start, trading_session
from app.providers.market.yahoo import current_quote
from app.providers.news.common import allowed, rss


@pytest.mark.parametrize("end,expected", [
    ("2026-12-08T12:00:00+08:00", "2026-12-07T12:00:00+08:00"),
    ("2026-06-15T12:00:00+08:00", "2026-06-13T04:00:00+08:00"),
    ("2026-11-30T12:00:00+08:00", "2026-11-28T02:00:00+08:00"),
    ("2026-04-06T12:00:00+08:00", "2026-04-03T04:00:00+08:00"),
])
def test_window(end, expected):
    assert report_start(datetime.fromisoformat(end)) == datetime.fromisoformat(expected)


@pytest.mark.parametrize("at,expected", [
    ("2026-12-07T08:00:00-05:00", "盘前"), ("2026-12-07T10:00:00-05:00", "常规盘"),
    ("2026-12-07T17:00:00-05:00", "盘后"), ("2026-12-06T21:00:00-05:00", "夜盘"),
    ("2026-12-25T12:00:00-05:00", "休市"), ("2026-11-27T14:00:00-05:00", "盘后"),
])
def test_sessions(at, expected):
    assert trading_session(datetime.fromisoformat(at)) == expected


def test_stale_future_and_previous_session_quotes():
    now = datetime.fromisoformat("2026-12-07T09:35:00-05:00")
    for delta in (timedelta(minutes=6), timedelta(minutes=31), timedelta(seconds=-1)):
        chart = {"meta":{"regularMarketTime":(now-delta).timestamp(), "regularMarketPrice":15}}
        assert current_quote("SPY", chart, now)["price"] is None


def test_rss_requires_original_date_and_publisher():
    import asyncio
    payload = """<rss version="2.0"><channel><item><title>A</title><link>https://example.com/1</link>
    <pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate></item><item><title>B</title><link>https://example.com.evil.test/2</link>
    <pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate></item><item><title>C</title>
    <link>https://example.com/3</link><updated>2026-12-07T10:00:00Z</updated></item></channel></rss>"""
    async def probe():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _:httpx.Response(200,text=payload))) as client:
            return await rss(client, "试验", {"domain":"example.com","url":"https://example.com/rss"})
    assert [r.title for r in asyncio.run(probe())] == ["A"]
    assert not allowed("https://example.com@outside.test/", "example.com")


def test_feedback_migration_preserves_and_checks_targets(tmp_path, monkeypatch):
    path = tmp_path / "migration.db"
    monkeypatch.setenv("SIDERA_DB", str(path))
    cfg = Config(str(ROOT/"alembic.ini"))
    command.upgrade(cfg, "0001")
    engine = engine_for(path)
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO event_cluster(id,symbols) VALUES(1,'[]')")
        conn.exec_driver_sql("INSERT INTO feedback(event_id,label,created_at) VALUES(1,'old',CURRENT_TIMESTAMP)")
    command.upgrade(cfg, "0002")
    with engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT event_id, news_item_id FROM feedback").one() == (1,None)
        conn.exec_driver_sql("INSERT INTO source VALUES(1,'test','rss','test','en','first','wire',1)")
        conn.exec_driver_sql("""INSERT INTO news_item(id,source_id,title,url,published_at,fetched_at,summary,language,symbols)
                             VALUES(2,1,'test','u',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'','en','[]')""")
        for targets in [(None,2), (1,2)]:
            conn.exec_driver_sql("INSERT INTO feedback(event_id,news_item_id,label,created_at) VALUES(?,?,'ok',CURRENT_TIMESTAMP)", targets)
        for targets in [(None,None), (None,888)]:
            with pytest.raises(IntegrityError):
                conn.exec_driver_sql("INSERT INTO feedback(event_id,news_item_id,label,created_at) VALUES(?,?,'bad',CURRENT_TIMESTAMP)", targets)
    with pytest.raises(RuntimeError, match="discard"):
        command.downgrade(cfg, "0001")
    engine.dispose()


def test_repeat_browser_import_preserves_distinct_history(tmp_path, monkeypatch):
    from sqlmodel import Session, select
    from app.db.models import Digest, ResearchNote, Watchlist
    from app.import_legacy import import_records

    path = tmp_path / "import.db"
    monkeypatch.setenv("SIDERA_DB", str(path))
    command.upgrade(Config(str(ROOT/"alembic.ini")), "head")
    engine = engine_for(path)
    archive = {"watch":["SPY","QQQ"], "notes":["A"], "templates":["B"],
               "history":[{"daily":True, "time":"2026-12-07T14:00:00+08:00", "news":[]}]}
    for _ in range(2):
        with Session(engine) as db, db.begin():
            import_records(db, archive, [])
    with Session(engine) as db:
        assert list(db.exec(select(Watchlist.symbol).order_by(Watchlist.position))) == ["SPY","QQQ"]
        assert set(db.exec(select(ResearchNote.kind))) == {"notes","templates","history"}
        assert len(db.exec(select(Digest)).all()) == 1
    engine.dispose()
