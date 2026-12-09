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
    assert client.get("/api/train/stats").json() == {"today":1,"total":1,"remaining":299}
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
