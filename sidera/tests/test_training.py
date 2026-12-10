import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.db.models import Feedback, NewsItem, Source, TrainingScore
from app.main import app
from app.obsidian import publish
from app.training.jobs import weekly
from app.training.scoring import score_batch

HEADERS = {"X-Sidera-Request": "settings"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SIDERA_DB", str(tmp_path / "test.db"))
    monkeypatch.setattr("app.main.schedule", lambda *_: type("Paused", (), {"shutdown":lambda *a,**k:None})())
    with TestClient(app) as c, Session(app.state.engine) as db:
        src = Source(name="财联社", kind="rss", url="https://www.cls.cn", language="zh", origin="首发", format="快讯")
        db.add(src)
        db.flush()
        for i in range(4):
            db.add(NewsItem(title=f"独立新闻{i}", source_id=src.id, url=f"https://www.cls.cn/{i}", language="zh",
                            published_at=datetime.now(UTC), fetched_at=datetime.now(UTC)))
        db.commit()
        yield c


def test_feedback_mixing_export_and_examples(client, monkeypatch):
    async def respond(provider, prompt, task, limit):
        assert provider == "deepseek"
        return {"text":json.dumps([dict(id=i,importance=n,confidence=c,impact="测试判断")
                                   for i,n,c in [(1,5,.95),(2,1,.9),(3,4,.35),(4,3,.8)]]), "model":"fixture"}
    gateway = app.state.gateway
    monkeypatch.setattr(gateway, "attempt", respond)
    asyncio.run(score_batch(app.state.engine, gateway))
    queue = client.get("/api/train/queue").json()
    assert [x["bucket"] for x in queue[:3]] == ["高分","低分","拿不准"]
    label = dict(news_item_id=queue[0]["id"], label="有用", rating=5, impact_correct=True, transcript="供应变化值得关注")
    for _ in range(2):
        assert client.post("/api/train/label", headers=HEADERS, json=label).is_success
    stats = client.get("/api/train/stats").json()
    assert (stats["today"], stats["total"], stats["remaining"], stats["reasons"]) == (1, 1, 299, 1)
    row, = client.get("/api/train/export").json()
    assert row["event_id"] is None and row["transcript"] == label["transcript"] and row["prediction"]["importance"] == 5
    assert len(client.get("/api/train/queue").json()) == 3
    async def check(provider, prompt, task, limit):
        assert label["transcript"] in prompt and "非美国央行" in prompt
        return {"text":"ok"}
    monkeypatch.setattr(gateway, "attempt", check)
    asyncio.run(gateway.run("news_score", "示例检查"))
    assert client.post("/api/train/voice",headers=HEADERS,content=b"invalid").status_code == 422


def test_weekly_and_safe_writes(client, tmp_path, monkeypatch):
    (tmp_path/".obsidian").mkdir()
    assert client.put("/api/settings/obsidian",json=dict(path=str(tmp_path), enabled=True),headers=HEADERS).is_success
    with Session(app.state.engine) as db, db.begin():
        db.add(Feedback(news_item_id=1, label="有用", rating=4, transcript="监管决定", created_at=datetime.now(UTC)-timedelta(days=8)))
    calls=[]
    async def answer(task,prompt):
        assert "监管决定" in prompt
        calls.append(task)
        return {"text":"建议提升重大监管决定优先级。"}
    monkeypatch.setattr(app.state.gateway,"run",answer)
    for _ in range(2):
        asyncio.run(weekly(app.state.engine,app.state.gateway))
    assert calls==["digest"]
    output, = (tmp_path/"Sidera/训练").glob("*.md")
    assert "generator: sidera" in output.read_text()
    output.write_text("个人评论\ngenerator: sidera")
    with pytest.raises(ValueError):
        publish(tmp_path,output.relative_to(tmp_path/"Sidera"),"替换")
    (tmp_path/"Sidera/跳转").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        publish(tmp_path,"跳转/错误.md","内容")


def test_milestone_and_balance(client, monkeypatch):
    from app.training import milestone
    engine = app.state.engine
    calls = []
    async def accepted():
        calls.append(True)
    monkeypatch.setattr(milestone, "send_reminder", accepted)
    def stats():
        return client.get("/api/train/stats").json()
    assert not stats()["need_reason"] and not stats()["need_negative"]
    with Session(engine) as db, db.begin():
        for i in range(299):
            db.add(Feedback(news_item_id=1,label="没用" if i<75 else "有用",rating=2,
                            transcript="理由" if i<45 else "",voice_reason=i<30,created_at=datetime.now(UTC)))
    asyncio.run(milestone.notify_ready(engine))
    assert not calls and not stats()["ready"]
    payload = dict(news_item_id=2,label="应该排更前",rating=4,transcript="   ",voice_reason=False)
    client.post("/api/train/label",headers=HEADERS,json=payload).raise_for_status()
    data=stats()
    assert data["ready"] and data["counts"]=={"有用":224,"没用":75,"应该排更前":1}
    assert (data["voice"], data["reasons"]) == (30,45)
    assert not data["need_negative"] and not data["need_reason"]
    for _ in range(2):
        asyncio.run(milestone.notify_ready(engine))
    assert calls==[True]
    payload["news_item_id"]=3
    client.post("/api/train/label",headers=HEADERS,json=payload).raise_for_status()
    assert stats()["need_negative"] and stats()["need_reason"]
