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
    label = dict(provenance="derek",news_item_id=queue[0]["id"], label="有用", rating=5, impact_correct=True, transcript="供应变化值得关注")
    for _ in range(2):
        assert client.post("/api/train/label", headers=HEADERS, json=label).is_success
    stats = client.get("/api/train/stats").json()
    assert (stats["today"], stats["total"], stats["remaining"], stats["reasons"]) == (1, 1, 299, 1)
    row, = client.get("/api/train/export").json()
    assert row["event_id"] is None and row["transcript"] == label["transcript"] and row["prediction"]["importance"] == 5
    assert len(client.get("/api/train/queue").json()) == 3
    async def check(provider, prompt, task, limit):
        assert label["transcript"] in prompt and "其他国家央行" in prompt
        return {"text":"ok"}
    monkeypatch.setattr(gateway, "attempt", check)
    asyncio.run(gateway.run("news_score", "示例检查"))
    assert client.post("/api/train/voice",headers=HEADERS,content=b"invalid").status_code == 422


def test_weekly_and_safe_writes(client, tmp_path, monkeypatch):
    (tmp_path/".obsidian").mkdir()
    assert client.put("/api/settings/obsidian",json=dict(path=str(tmp_path), enabled=True),headers=HEADERS).is_success
    with Session(app.state.engine) as db, db.begin():
        db.add(Feedback(provenance="derek",news_item_id=1, label="有用", rating=4, transcript="监管决定", created_at=datetime.now(UTC)-timedelta(days=8)))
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
    async def accepted(view):
        calls.append(True)
    monkeypatch.setattr(milestone, "send_reminder", accepted)
    def stats():
        return client.get("/api/train/stats").json()
    assert not stats()["need_reason"] and not stats()["need_negative"]
    with Session(engine) as db, db.begin():
        for i in range(299):
            item = NewsItem(source_id=1,title="样本",url=f"https://www.cls.cn/sample/{i}",language="zh",
                            published_at=datetime.now(UTC),fetched_at=datetime.now(UTC))
            db.add(item)
            db.flush()
            db.add(Feedback(provenance="derek",news_item_id=item.id,label="没用" if i<75 else "有用",rating=2,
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


def test_perspectives_are_independent(client, monkeypatch):
    from app.markets import classify
    assert classify("上交所与港交所发布新规") == ["A股", "港股"]
    assert classify("美联储公布决定") == ["美股"]
    assert classify("海外地震") == ["全球"]
    with Session(app.state.engine) as db, db.begin():
        item = db.get(NewsItem, 1)
        item.markets = ["港股"]
        db.add(item)
    batch = client.get("/api/train/queue?mixed=true").json()
    assert next(x for x in batch if x["id"] == 1)["perspective"] == "中国市场"
    for view, tag in [("美股","没用"), ("中国市场","有用")]:
        args = dict(provenance="derek",news_item_id=1,perspective=view,label=tag,rating=3,transcript=view+"专属样本")
        for _ in range(2):
            client.post("/api/train/label",headers=HEADERS,json=args).raise_for_status()
        stats = client.get("/api/train/stats",params={"perspective":view}).json()
        assert stats["total"] == stats["counts"][tag] == 1
        row, = client.get("/api/train/export",params={"perspective":view}).json()
        assert row["label"] == tag and row["perspective"] == view
    assert 1 not in [x["id"] for x in client.get("/api/train/queue?mixed=true").json()]
    async def respond(provider,prompt,task,limit):
        assert "中国市场专属样本" in prompt and "美股专属样本" not in prompt
        assert "央行、证监会、国务院" in prompt and "非美国央行" not in prompt
        return {"text":json.dumps([dict(id=i,importance=4,confidence=.9,impact="测试") for i in (2,3,4)]),"model":"测试"}
    monkeypatch.setattr(app.state.gateway,"attempt",respond)
    asyncio.run(score_batch(app.state.engine, app.state.gateway, "中国市场"))
    with Session(app.state.engine) as db:
        assert {s.perspective for s in db.exec(select(TrainingScore))} == {"中国市场"}


def test_labels_reach_scoring_and_rescore_overwrites(client, monkeypatch):
    from app.training.scoring import examples, rescore
    engine = app.state.engine
    with Session(engine) as db, db.begin():
        db.add(Feedback(provenance="derek",news_item_id=1, label="没用", rating=1, transcript="", created_at=datetime.now(UTC)))
        db.add(Feedback(provenance="derek",news_item_id=2, label="有用", rating=4, transcript="科技龙头", created_at=datetime.now(UTC)))
        db.add(TrainingScore(news_item_id=3, perspective="美股", importance=5, confidence=.9, impact="旧", model="旧",
                             scored_at=datetime.now(UTC)))
    shown = json.loads(examples(engine))
    assert [x["title"] for x in shown] == ["独立新闻1", "独立新闻0"] and "reason" not in shown[1]
    prompts = []
    async def respond(provider, prompt, task, limit):
        prompts.append(prompt)
        ids = json.loads(next(line for line in prompt.split("\n") if line.startswith("{")))
        return {"text": json.dumps([dict(id=int(i), importance=1, confidence=.9, impact="") for i in ids]), "model": "新"}
    monkeypatch.setattr(app.state.gateway, "attempt", respond)
    result = asyncio.run(rescore(engine, app.state.gateway, datetime.now(UTC) - timedelta(hours=1), size=1, progress=lambda _: None))
    assert result == dict(perspective="美股", total=2, failed=0)
    assert all("独立新闻0" in p and "与「没用」同类" in p for p in prompts)
    with Session(engine) as db:
        scores = {s.news_item_id: s.model for s in db.exec(select(TrainingScore))}
    assert scores == {3: "新", 4: "新"}


def test_low_scores_thin_out_once_negatives_suffice(client):
    engine = app.state.engine
    with Session(engine) as db, db.begin():
        for i in range(30):
            item = NewsItem(source_id=1, title=f"低{i}", url=f"https://www.cls.cn/low/{i}", language="zh",
                            published_at=datetime.now(UTC), fetched_at=datetime.now(UTC))
            db.add(item)
            db.flush()
            db.add(TrainingScore(news_item_id=item.id, perspective="美股", importance=1, confidence=.9, impact="",
                                 model="m", scored_at=datetime.now(UTC)))
    def lows():
        return sum(x["bucket"] == "低分" for x in client.get("/api/train/queue?limit=20").json())
    assert lows() == 16  # the other four slots are unscored stories
    client.post("/api/train/label", headers=HEADERS,
                json=dict(news_item_id=1, label="没用", rating=1)).raise_for_status()
    assert lows() == 2


def test_review_filters_cached_and_fallback_questions(client):
    from app.db.models import Watchlist
    from app.providers.llm.storage import save
    from app.training.selection import KEY

    engine = app.state.engine
    with Session(engine) as db, db.begin():
        for index, title in enumerate([
            "瑞鹄模具：拟回购公司股份用于注销",
            "华凯易佰：首次回购占总股本0.11%",
            "中芯国际：公布上季度晶圆产能和收入指引",
            "全筑股份：连续四个交易日涨停，子公司不涉及光刻机业务",
        ], 1):
            item = db.get(NewsItem, index)
            item.title = title
            item.markets = ["A股"]
            db.add(item)
        save(db, KEY, "[1,2,3,4]")

    def current_ids():
        return [row["id"] for row in client.get("/api/train/queue?mixed=true").json()]

    assert current_ids() == [3]
    with Session(engine) as db, db.begin():
        save(db, KEY, "[]")
        db.add(Watchlist(name="瑞鹄模具", symbol="002997.SZ", position=1, added_at=datetime.now(UTC)))
    assert set(current_ids()) == {1, 3}


def test_reworded_story_after_feedback(client):
    with Session(app.state.engine) as db, db.begin():
        for i, title in enumerate([
            "报道：OpenAI 11月年化营收比内部目标低近20%",
            "营收不及预期，OpenAI急了：上市前夕全力拼营收",
            "OpenAI 发布新模型",
            "【专家：供需协同发力，是明年房地产调控的重点】中央经济工作会议提出",
        ], 1):
            db.get(NewsItem, i).title = title
    client.post("/api/train/label", headers=HEADERS,
                json=dict(news_item_id=1, label="有用", rating=5)).raise_for_status()
    assert [row["id"] for row in client.get("/api/train/queue?mixed=true").json()] == [3]


def test_macro_replay_pairs():
    from app.training.review import covers_forecasts
    reports = [{"title":"核心PCE同比 3.41%，预期 3.3%"}, {"title":"环比0.2%，预期0.2%"}]
    assert covers_forecasts(reports, "同比3.41%（预期3.30%），环比0.2%（预期0.2%）")
    assert not covers_forecasts(reports, "同比3.41%（预期3.3%），环比0.2%")
    assert not covers_forecasts(reports, "同比3.41%（预期0.2%），环比0.2%（预期3.3%）")


def test_composite_training(client):
    from app.training.synthesis import KEY, save
    card = dict(id=1, reports=[dict(id=1),dict(id=2)], title="综合PCE", summary="月度和季度", importance=4, impact="中性")
    with Session(app.state.engine) as db, db.begin():
        save(db,KEY,json.dumps([card]))
    path = "/api/train/queue?mixed=true"
    batch = client.get(path).json()
    assert batch[0]["title"] == card["title"]
    assert all(x["id"] not in (1,2) for x in batch[1:])
    assert client.post("/api/train/label",headers=HEADERS,json=dict(news_item_id=1,label="有用",rating=4,transcript="注意预期")).is_success
    assert all(x["id"] not in (1,2) for x in client.get(path).json())
    assert client.get("/api/train/history").json()["items"][0]["title"] == card["title"]
    row, = client.get("/api/train/export").json()
    assert row["prediction"] == card and row["transcript"] == "【综合反馈】注意预期"


def test_monthly_pce_only_jin10():
    from app.training.synthesis import pce_inputs
    facts = [dict(source="金十数据",title=f"美国11月{k}PCE物价指数{rate} 0.2%，预期0.20%")
             for k in ("核心","") for rate in ("年率","月率")]
    facts.append(dict(source="金十数据",title="美国11月核心PCE物价指数年率创三年来新高"))
    extra = [dict(facts[0],source="华尔街见闻"),dict(source="金十数据",title="三季度核心PCE终值")]
    assert pce_inputs(extra+facts) == facts
    with pytest.raises(ValueError):
        pce_inputs(extra+facts[1:])


def test_earnings_sources_and_call():
    from app.training.earnings import checked_earnings
    rows = [dict(id=4,title="财报电话会",summary="营收221亿美元，预期213.15亿美元。交付提前6周。")]
    raw = dict(metrics=[dict(name="营收",actual="221",expected="213.15",unit="亿美元",ref=4)],
               outlook=[],call=[dict(name="CEO",text="交付提前6周",ref=4)])
    assert checked_earnings(raw,rows)==raw
    with pytest.raises(ValueError):
        checked_earnings(dict(raw,call=[]),rows)
    raw["metrics"][0]["expected"]="215"
    with pytest.raises(ValueError):
        checked_earnings(raw,rows)


def test_earnings_early_cutoff_and_profit_rows():
    from app.training.earnings import available_fragments, checked_earnings
    row = dict(id=1,title="净利润12亿美元，营业利润18亿美元，云业务营收25亿美元",
               summary="",url="https://flash.jin10.com/detail/1",
               published_at="2026-12-14T22:20:00+00:00",fetched_at="2026-12-14T23:58:00+00:00")
    rows = [row,dict(row,fetched_at="2026-12-15T01:21:00+00:00"),dict(row,title="财报汇总"),
            dict(row,published_at="2026-12-15T00:01:00+00:00"),dict(row,fetched_at=None)]
    assert available_fragments(rows,datetime.fromisoformat("2026-12-15T08:00:00+08:00")) == [row]
    data = dict(metrics=[dict(name=name,actual=n,unit="亿美元",ref=1)
                         for name,n in [("净利润","12"),("营业利润","18"),("云业务营收","25")]],outlook=[],call=[])
    assert [m["name"] for m in checked_earnings(data,[row])["metrics"]] == ["净利润","营业利润"]


def test_rolling_batches_exclude_seeds(client, monkeypatch):
    from app.training.scoring import coverage
    engine = app.state.engine
    now = datetime.now(UTC)
    with Session(engine) as db, db.begin():
        for i in range(5, 29):
            db.add(NewsItem(title=str(i), source_id=1, url=f"https://www.cls.cn/{i}", language="zh",
                            published_at=now-timedelta(hours=25 if i == 28 else 1), fetched_at=now))
    batches = []

    async def respond(provider, prompt, task, limit):
        ids = list(map(int, json.loads(next(line for line in prompt.splitlines() if line.startswith("{")))))
        batches.append(ids)
        return {"text":json.dumps([dict(id=i,importance=4,confidence=.9,impact="") for i in ids]),"model":"fake"}

    monkeypatch.setattr(app.state.gateway, "attempt", respond)
    asyncio.run(score_batch(engine, app.state.gateway))
    assert list(map(len, batches)) == [8, 8, 8]
    assert 28 not in sum(batches, [])
    with Session(engine) as db:
        assert coverage(db, "美股", now)[:2] == (27, 3)
        assert coverage(db, "中国市场", now)[:2] == (27, 27)


def test_balanced_examples():
    from app.training.scoring import balanced
    from collections import Counter
    rows = [(Feedback(label=label), "") for label in ("有用","没用","应该排更前") for _ in range(50)]
    chosen = balanced(rows)
    assert sorted(Counter(f.label for f, _ in chosen).values()) == [13, 13, 14]


def test_stop_catchup_when_remaining_at_ten_percent(client, monkeypatch):
    from app.training.scoring import score_batch
    engine = app.state.engine
    now = datetime.now(UTC)
    with Session(engine) as db, db.begin():
        for i in range(5, 11):
            db.add(NewsItem(title=str(i), source_id=1, url=f"https://www.cls.cn/{i}", language="zh",
                            published_at=now, fetched_at=now))
        db.flush()
        db.add(TrainingScore(news_item_id=1, perspective="美股", importance=1, confidence=.8,
                             impact="", model="fake", scored_at=now))
    batches = []

    async def score(engine, gateway, items, perspective):
        batches.append(len(items))
        with Session(engine) as db, db.begin():
            for item in items:
                db.add(TrainingScore(news_item_id=item.id, perspective=perspective, importance=1,
                                     confidence=.8, impact="", model="fake", scored_at=now))

    monkeypatch.setattr("app.training.scoring.score_items", score)
    asyncio.run(score_batch(engine, None))
    assert batches == [8]


def test_cloud_china_retains_baseline_local_fits_context(client, monkeypatch):
    from app.providers.llm.gateway import ModelFailure
    with Session(app.state.engine) as db, db.begin():
        for i in range(1, 46):
            if i > 4:
                db.add(NewsItem(id=i, title=str(i), source_id=1, url=f"https://www.cls.cn/{i}", language="zh",
                                published_at=datetime.now(UTC), fetched_at=datetime.now(UTC)))
        db.flush()
        for i in range(1, 46):
            db.add(Feedback(provenance="derek",news_item_id=i, label="有用", perspective="中国市场", rating=4,
                            transcript="行业", created_at=datetime.now(UTC)))
    sizes = []

    async def respond(provider, prompt, task, limit):
        sizes.append((provider, len(json.loads(next(line for line in prompt.splitlines() if line.startswith("["))))))
        if provider == "deepseek":
            raise ModelFailure("mock")
        return {"text":"ok"}

    gateway = app.state.gateway
    monkeypatch.setattr(gateway, "attempt", respond)
    asyncio.run(gateway.run("news_score", "test", perspective="中国市场"))
    assert sizes == [("deepseek", 45), ("qwen", 40)]


def test_partial_scores_reuse_and_retries(client, monkeypatch):
    from app.db.models import ScoreAudit
    from app.training.pool import plan
    from app.training.scoring import score_items
    engine=app.state.engine
    with Session(engine) as db, db.begin():
        db.get(NewsItem,2).title=db.get(NewsItem,1).title
        db.get(NewsItem,3).title="小公司股价涨停"
        db.get(NewsItem,4).title="英伟达股价涨停"
    _, rows=plan(engine,"美股",datetime.now(UTC))
    assert len(rows)==2
    leader=next(n for n in rows if n.id==4)
    rep=next(n for n in rows if n.id!=4)
    async def partial(*a,**kw):
        return {"text":json.dumps([dict(id=rep.id,importance=4,confidence=.9,impact=""),dict(id=4,importance=9)]),"model":"fake"}
    monkeypatch.setattr(app.state.gateway,"run",partial)
    for i in range(3):
        asyncio.run(score_items(engine,app.state.gateway,rows if i==0 else [leader]))
    assert not plan(engine,"美股",datetime.now(UTC))[1]
    with Session(engine) as db:
        assert db.get(ScoreAudit,(4,"美股")).failures==3
        assert db.get(ScoreAudit,(3,"美股")).reason=="行情综述"
        assert db.get(TrainingScore,(1,"美股")).importance==db.get(TrainingScore,(2,"美股")).importance==4


def test_provider_pause(client, monkeypatch):
    from app.providers.llm.gateway import ModelFailure
    from app.providers.llm import gateway as module
    clock=[1000]
    monkeypatch.setattr(module.time,"time",lambda:clock[0])
    calls=[]
    async def attempt(provider,*args):
        calls.append(provider)
        if provider=="deepseek" and clock[0]==1000:
            raise ModelFailure("mock")
        return {"text":"ok"}
    gw=app.state.gateway
    monkeypatch.setattr(gw,"_attempt",attempt)
    for i in range(3):
        asyncio.run(gw.run("chat","test"))
    assert calls==["deepseek","qwen","deepseek","qwen","qwen"]
    assert client.get("/api/train/availability").json()["paused"]
    clock[0]+=1801
    asyncio.run(gw.run("chat","test"))
    assert calls[-1]=="deepseek" and not gw.paused("deepseek")


def test_select_only_on_demand(client,monkeypatch):
    from app.training import selection
    clock=[30000]
    monkeypatch.setattr(selection.time,"time",lambda:clock[0])
    monkeypatch.setattr(selection,"sample",lambda *_:[{"id":1,"title":"测试"}])
    calls=[]
    async def choose(*args):
        calls.append(1)
        return {"text":"[1]"}
    monkeypatch.setattr(app.state.gateway,"run",choose)
    for seconds in (0,10,21601):
        clock[0]+=seconds
        assert client.post("/api/train/curate?manual=true",headers=HEADERS).is_success
    assert len(calls)==1


def test_prefix_stays_fixed(client,monkeypatch):
    gw=app.state.gateway
    prompts=[]
    async def answer(provider,prompt,*args):
        prompts.append(prompt)
        return {"text":"ok"}
    monkeypatch.setattr(gw,"attempt",answer)
    for i in (1,2):
        with Session(app.state.engine) as db, db.begin():
            db.add(Feedback(provenance="derek",news_item_id=i,label="有用",rating=3,created_at=datetime.now(UTC)))
        asyncio.run(gw.run("news_score",f"本批{i}"))
    assert prompts[0].split("本批")[0]==prompts[1].split("本批")[0]
    from app.training.rules import TAIL
    assert prompts[0].endswith("本批1"+TAIL) and prompts[1].endswith("本批2"+TAIL)


def test_alert_lifecycle(client,monkeypatch):
    from app.alerts import record,deliver
    from app.breaking import Verdict,BJ
    from app.db.models import CalendarEvent
    from app.event_search import ORIGIN
    engine=app.state.engine
    headers={"origin":ORIGIN,"X-Sidera-Calendar":"1"}
    def feed(body=None):
        return client.post("http://127.0.0.1:8765/api/calendar/alerts",headers=headers,json=body or {}).json()
    def add(i,when,status):
        with Session(engine) as db,db.begin():
            n=db.get(NewsItem,i)
            n.title="卢特尼克参议院听证会"+status
            n.published_at=datetime.now(UTC)-timedelta(minutes=6-i)
            record(db,n,Verdict(points=[1,1,1,1,1],direct=True,subject="卢特尼克",event="听证",
                impact="方向不明",why="国会调查",stocks=["NVDA"],when=when,status=status))
    assert client.get("/api/alerts/switch").json()=={"enabled":False}
    add(1,"2030-12-10","预告")
    add(2,"2030-12-10","取消")
    assert feed()[0]["status"]=="取消"
    add(3,"2030-12-17","改期")
    row,=feed()
    assert row["date"]=="2030-12-17" and not row["banner"]
    add(4,"","已发生")
    row,=feed()
    assert row["banner"]
    asyncio.run(deliver(engine,datetime.now(BJ)))
    assert feed(dict(id=row["id"],action="有用"))[0]["vote"]=="有用"
    with Session(engine) as db:
        assert db.exec(select(Feedback)).one().news_item_id==4
        assert db.exec(select(CalendarEvent)).one().kind=="突发"
    assert feed(dict(id=row["id"],action="关闭"))==[]


def test_breaking_direction_rumor_screen_and_retry():
    from app.breaking import screen,judge,level
    n=NewsItem(title="英伟达遭政府调查",summary="",symbols=[],published_at=datetime.now(UTC))
    class Mock:
        calls=0
        async def run(self,*args):
            self.calls+=1
            if self.calls==1:
                return {"text":"broken"}
            return {"text":json.dumps(dict(points=[2,1,1,1,2],subject="英伟达",event="政府调查",
                direct=True,impact="利空",why="调查风险",stocks=["NVDA"],when="",status="待定"))}
    gw=Mock()
    v=asyncio.run(judge(gw,n))
    assert gw.calls==2 and screen(n)=="监管" and level(n,v)=="突发"
    v.impact="利好"
    assert level(n,v)=="突发"
    v.points[-1]=0
    assert level(n,v)=="待证实"
    n.title="网传英伟达遭政府调查"
    assert not screen(n)


def test_alert_daily_limit_and_merge(client,monkeypatch):
    from app.alerts import deliver,BJ,record
    from app.breaking import Verdict
    from app.db.models import CalendarEvent
    engine=app.state.engine
    now=datetime.now(BJ)
    sent=[]
    async def collect(rows):
        sent.append(len(rows))
    monkeypatch.setattr("app.alerts.push",collect)
    assert client.put("/api/alerts/switch",headers=HEADERS,json={"enabled":True}).json()["enabled"]
    for i in range(6):
        with Session(engine) as db,db.begin():
            for j in range(2):
                n=db.get(NewsItem,j+1)
                n.title=f"英伟达收购公司{i}{j}"
                record(db,n,Verdict(points=[2,2,2,2,2],impact="利好",subject="英伟达",event=n.title,
                    why="扩大产能",stocks=["NVDA"],when="",status="已发生",direct=False))
        asyncio.run(deliver(engine,now))
    assert sent==[2]*5
    asyncio.run(deliver(engine,now+timedelta(days=1)))
    assert sent==[2]*6
    with Session(engine) as db:
        assert len(db.exec(select(CalendarEvent)).all())==12


def test_breaking_reserved_cap_and_disabled_delivery(client):
    from app.providers.llm.storage import reserve, BudgetExceeded, save
    engine=app.state.engine
    with Session(engine) as db,db.begin():
        save(db,"daily_limit","1")
    with pytest.raises(BudgetExceeded,match="突发额度"):
        reserve(engine,"breaking","deepseek","x"*900000,1024)


def test_provenance_confirmation_and_conflict(client):
    from app.training.scoring import examples
    engine=app.state.engine
    with Session(engine) as db,db.begin():
        db.get(NewsItem,3).title="财政部年度政策"
        for i,source in enumerate(["unknown","codex_draft","derek"],1):
            db.add(Feedback(news_item_id=i,label="没用",rating=1,provenance=source,
                            perspective="中国市场",created_at=datetime.now(UTC)))
    assert [r["title"] for r in json.loads(examples(engine,"中国市场"))]==["独立新闻1"]
    history=client.get("/api/train/history").json()["items"]
    for row in history:
        res=client.post(f"/api/train/history/{row['id']}/confirm",headers=HEADERS)
        assert res.status_code==(200 if row["provenance"]=="codex_draft" else 409)
    assert {x["provenance"] for x in client.get("/api/train/history").json()["items"]}=={"unknown","codex_confirmed","derek"}


def test_screening_does_not_enable_delivery(client):
    assert client.get("/api/alerts/live").json()=={"enabled":False}
    assert client.put("/api/alerts/live",headers=HEADERS,json={"enabled":True}).json()["enabled"]
    assert not client.get("/api/alerts/switch").json()["enabled"]
