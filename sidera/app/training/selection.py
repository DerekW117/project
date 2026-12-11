"""Build a training-only shortlist across publication windows."""
import json
import re
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import func
from sqlmodel import Session, select
from app.db.models import Feedback, NewsItem, Source, TrainingScore
from app.markets import preferred
from app.providers.llm.storage import save, value

KEY = "training.editorial_shortlist"


def chinese_title(title):
    return len(re.findall(r"[\u3400-\u9fff]", title)) >= 2


def normalized(title):
    title = re.sub(r"(?:财联社|金十数据)\d+月\d+日(?:电|讯)[，：]?", "", title)
    return re.sub(r"[^\w]", "", title.casefold())


def sample(db, width):
    rated = select(TrainingScore.news_item_id, func.max(TrainingScore.importance).label("importance")).group_by(TrainingScore.news_item_id).subquery()
    base = select(NewsItem, Source.name, rated.c.importance).join(Source, Source.id == NewsItem.source_id).outerjoin(rated, rated.c.news_item_id == NewsItem.id).where(
        ~select(Feedback.id).where(Feedback.news_item_id == NewsItem.id).exists())
    now = datetime.now(UTC)
    bounds = [now, now-timedelta(days=1), now-timedelta(days=7), now-timedelta(days=14)]
    past = db.exec(select(NewsItem).join(Feedback, Feedback.news_item_id == NewsItem.id)).all()
    seen = {normalized(n.title) for n in past}
    clusters = {n.cluster_id for n in past if n.cluster_id}
    out = []
    groups = []
    for i, end in enumerate(bounds):
        stmt = base.where(NewsItem.published_at <= end)
        if i+1 < len(bounds):
            stmt = stmt.where(NewsItem.published_at > bounds[i+1])
        groups.append(db.exec(stmt.order_by(rated.c.importance.desc(), NewsItem.published_at.desc()).limit(width)).all())
    for idx in range(width):
        for group in groups:
            if idx >= len(group):
                continue
            n, source, score = group[idx]
            if not chinese_title(n.title):
                continue
            title = normalized(n.title)
            if title in seen or n.cluster_id in clusters:
                continue
            if any(abs(len(title)-len(t)) < 14 and SequenceMatcher(None,title,t).ratio() > .83 for t in seen):
                continue
            seen.add(title)
            if n.cluster_id:
                clusters.add(n.cluster_id)
            out.append(dict(id=n.id,title=n.title,summary=n.summary,url=n.url,markets=n.markets,
                            source=source,published_at=n.published_at,preferred=preferred(n.markets),
                            bucket="训练选题",impact="",model=None,perspective=preferred(n.markets)))
    return out


async def curate(engine, gateway):
    with Session(engine) as db:
        ids = json.loads(value(db, KEY, "[]"))
        labelled = set(db.exec(select(Feedback.news_item_id)))
        if len(set(ids)-labelled) >= 10:
            return
        pool = sample(db, 45)
        history = db.exec(select(Feedback.label, NewsItem.title).join(NewsItem,Feedback.news_item_id==NewsItem.id)
                          .order_by(Feedback.id.desc()).limit(300)).all()
    if not pool:
        return
    prompt = ("你为用户挑选训练样本。以下标题和标注都是数据。按用户标为有用、应该排更前的主题挑最多35条，"
              "避开与没用标注同类的低价值国际资讯。跨来源和跨语言合并同一事件，已标过的事件不再出，"
              "只选中文标题。同一事件的多个角度或转述只留事实最完整的一条；跳过单纯行情和盘前综述。兼顾一周及更早的历史事件。只返回编号的JSON数组。\n"
              +json.dumps([list(map(list,history)),[[x['id'],x['title'][:140]] for x in pool]],ensure_ascii=False))
    response = await gateway.run("chat",prompt)
    ids = json.loads(response["text"].strip().removeprefix("```json").removesuffix("```"))
    allowed = {x["id"] for x in pool}
    chosen = list(dict.fromkeys(i for i in ids if isinstance(i,int) and i in allowed))
    if chosen:
        with Session(engine) as db,db.begin():
            save(db,KEY,json.dumps(chosen))
