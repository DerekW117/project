from datetime import datetime
import pytest
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from sqlmodel import Session, select

from app.main import app
from app.db.models import Setting, LLMCall
from app.providers.llm import storage

HEADERS = {"x-sidera-request":"settings"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SIDERA_DB", str(tmp_path/"p2.sqlite"))
    with TestClient(app) as c:
        yield c


def test_credentials_and_origin(client, monkeypatch):
    box = Fernet(Fernet.generate_key())
    monkeypatch.setattr(storage, "cipher", lambda create=False:box)
    payload = {"provider":"deepseek","key":"fixture-only-1234"}
    assert client.put("/api/settings/keys",json=payload).status_code == 403
    res = client.put("/api/settings/keys",headers=HEADERS,json=payload)
    assert res.json() == {"last_four":"1234"}
    settings = client.get("/api/settings")
    assert "fixture-only" not in settings.text
    assert set(settings.json()["tasks"].values()) == {"deepseek"}
    with Session(app.state.engine) as db:
        row = db.exec(select(Setting).where(Setting.name=="key.deepseek")).one()
        assert row.value is None and box.decrypt(row.encrypted_value).decode()==payload["key"]
    res = client.put("/api/settings/keys",headers=HEADERS,json={"key":"fixture-only-secret"})
    assert res.status_code==422 and "fixture-only" not in res.text


def test_budget_reservation_and_release(client):
    from app.providers.llm.storage import reserve, finish, BudgetExceeded
    engine = app.state.engine
    prefs = client.get("/api/settings").json()
    assert prefs["daily_limit"] == 1
    limit = storage.cost(storage.MODELS["deepseek"],129,128)
    r=client.put("/api/settings",headers=HEADERS,json={"tasks":prefs["tasks"],"daily_limit":limit})
    assert r.status_code==200
    id1=reserve(engine,"connection_test","deepseek","a",128)
    with pytest.raises(BudgetExceeded):
        reserve(engine,"connection_test","deepseek","a",128)
    assert client.get("/api/settings").json()["paused"]
    finish(engine,id1,50,False,"failed")
    id2=reserve(engine,"connection_test","deepseek","a",128)
    finish(engine,id2,15,True,"estimated",(3,2),storage.MODELS["deepseek"])
    r=client.get("/api/usage").json()["models"][0]
    assert (r["calls"],r["input"],r["output"])==(2,3,2)
    with Session(engine) as db:
        assert r["cost"]==storage.flash_cost(db.get(LLMCall,id2).called_at,0,3,2)


def test_fallback_is_not_a_cloud_connection_test(client, monkeypatch):
    from app.providers.llm.gateway import ModelFailure
    seen=[]
    async def fail_cloud(provider,prompt,task,limit):
        seen.append(provider)
        if provider!="qwen":
            raise ModelFailure("missing")
        return {"provider":provider,"text":"ok"}
    monkeypatch.setattr(app.state.gateway,"attempt",fail_cloud)
    assert client.post("/api/settings/test/deepseek",headers=HEADERS).status_code==503
    assert seen==["deepseek"]
    r=client.post("/api/models/run",headers=HEADERS,json={"task":"chat","prompt":"hello"})
    assert r.json()["provider"]=="qwen" and seen[-2:]==["deepseek","qwen"]
