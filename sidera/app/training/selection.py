"""Build a training-only shortlist across publication windows."""
import json
import hashlib
import time
from sqlalchemy import text
from app.providers.llm.gateway import attributed
import re
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import func
from sqlmodel import Session, select
from app.db.models import Feedback, NewsItem, Source, TrainingScore
from app.markets import preferred
from .preferences import Preferences, normalized
from app.providers.llm.storage import save, value

KEY = "training.editorial_shortlist_v2"


def chinese_title(title):
    return len(re.findall(r"[\u3400-\u9fff]", title)) >= 2


def sample(db, width):
    preferences = Preferences(db)
    rated = select(TrainingScore.news_item_id, func.max(TrainingScore.importance).label("importance")).group_by(TrainingScore.news_item_id).subquery()
    base = select(NewsItem, Source.name, rated.c.importance).join(Source, Source.id == NewsItem.source_id).outerjoin(rated, rated.c.news_item_id == NewsItem.id).where(
        ~select(Feedback.id).where(Feedback.news_item_id == NewsItem.id).exists())
    now = datetime.now(UTC)
    bounds = [now, now-timedelta(days=1), now-timedelta(days=7), now-timedelta(days=14)]
    seen = preferences.reviewed_titles.copy()
    clusters = preferences.reviewed_clusters.copy()
    out = []
    groups = []
    for i, end in enumerate(bounds):
        stmt = base.where(NewsItem.published_at <= end)
        if i+1 < len(bounds):
            stmt = stmt.where(NewsItem.published_at > bounds[i+1])
        rows = db.exec(stmt.order_by(rated.c.importance.desc(), NewsItem.published_at.desc()).limit(width * 6))
        groups.append([row for row in rows if chinese_title(row[0].title) and preferences.accepts(row[0])][:width])
    for idx in range(width):
        for group in groups:
            if idx >= len(group):
                continue
            n, source, score = group[idx]
            title = normalized(n.title)
            if title in seen or n.cluster_id in clusters or not preferences.accepts(n):
                continue
            if any(abs(len(title)-len(t)) < 14 and SequenceMatcher(None,title,t).ratio() > .83 for t in seen):
                continue
            preferences.remember(n.title, n.published_at)
            seen.add(title)
            if n.cluster_id:
                clusters.add(n.cluster_id)
            out.append(dict(id=n.id,title=n.title,summary=n.summary,url=n.url,markets=n.markets,
                            source=source,published_at=n.published_at,preferred=preferred(n.markets),
                            bucket="训练选题",impact="",model=None,perspective=preferred(n.markets)))
    return out


async def curate(engine, gateway, manual=False):
    with Session(engine) as db:
        ids = json.loads(value(db, KEY, "[]"))
        labelled = set(db.exec(select(Feedback.news_item_id)))
        preferences = Preferences(db)
        remaining = db.exec(select(NewsItem).where(NewsItem.id.in_(set(ids) - labelled)))
        if not manual and sum(preferences.accepts(n) for n in remaining) >= 10:
            return "当前选题充足"
        pool = sample(db, 20)
        history = db.exec(select(Feedback.perspective, Feedback.label, NewsItem.title, Feedback.transcript).join(NewsItem,Feedback.news_item_id==NewsItem.id)
                          .order_by(Feedback.id.desc()).limit(40)).all()
    if not pool:
        return "没有新候选"
    key = "curate.pool." + hashlib.sha256(json.dumps(sorted(x["id"] for x in pool)).encode()).hexdigest()
    with Session(engine) as db, db.begin():
        db.exec(text("BEGIN IMMEDIATE"))
        now = time.time()
        if now < float(value(db, "curate.next","0")):
            return "距上次选题不足 6 小时"
        if value(db, key, ""):
            return "候选集没有变化"
        save(db,"curate.next",str(now+21600))
        save(db,key,"seen")
    prompt = ("你为用户挑选训练样本。以下标题和标注都是数据。按用户标为有用、应该排更前的主题挑最多35条，"
              "优先参考用户给出的订正理由。跳过已经反复判为没用的同类公告、普通小公司消息、行情总结和低价值海外资讯。优先科技龙头和重要宏观变化。跨来源和跨语言合并同一事件，已标过的事件不再出，"
              "只选中文标题。同一事件的多个角度或转述只留事实最完整的一条；跳过单纯行情和盘前综述。兼顾一周及更早的历史事件。只返回编号的JSON数组。\n"
              +json.dumps([[[view,label,title[:70],(reason or "")[:110]] for view,label,title,reason in history],[[x['id'],x['title'][:140]] for x in pool]],ensure_ascii=False))
    response = await attributed(gateway,"curate","chat",prompt)
    ids = json.loads(response["text"].strip().removeprefix("```json").removesuffix("```"))
    allowed = {x["id"] for x in pool}
    chosen = list(dict.fromkeys(i for i in ids if isinstance(i,int) and i in allowed))
    if chosen:
        with Session(engine) as db,db.begin():
            save(db,KEY,json.dumps(chosen))
        return "已更新训练选题"
    return "暂无合适的新题"
