"""Build a rolling, auditable queue without deleting rejected training candidates."""
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from sqlmodel import Session, select

from app.db.models import Feedback, NewsItem, ScoreAudit, TrainingScore
from app.providers.llm.storage import BJ
from .preferences import LEADERS, POLICY, NOISE, ROUTINE, FOREIGN, Preferences, normalized, topic

MACRO = re.compile(r'GDP|PMI|CPI|PCE|ADP|PPI|非农|就业|通胀|利率|降息|加息|失业|FOMC|零售销售|初请|JOLTS|Fed\b|payroll', re.I)


def event_key(item):
    if item.cluster_id:
        return ("cluster", item.cluster_id)
    stamp = item.published_at
    day = (stamp if stamp.tzinfo else stamp.replace(tzinfo=UTC)).astimezone(BJ).date()
    title = item.title
    release = re.search(r'美国(?:\d{4}年)?(\d{1,2}月)(?:核心)?(CPI|PPI|PCE|ADP|非农)', title, re.I)
    if release:
        return (day, "release", release[1], release[2].upper())
    tag = topic(title)
    return (day, tag if tag else normalized(title) or item.id)


def exclusion(item, pref, view):
    title = item.title
    watched = pref.symbols.intersection(s.upper() for s in item.symbols) or any(
        n in title.casefold() for n in pref.names)
    if watched or LEADERS.search(title) or POLICY.search(title) or MACRO.search(title):
        return ""
    markets = set(item.markets)
    if markets and ((markets <= {"港股", "A股"} and view == "美股") or
                    (markets == {"美股"} and view == "中国市场")):
        return "仅属其他市场"
    for pattern, reason in ((NOISE,"行情综述"), (ROUTINE,"日常公告"), (FOREIGN,"海外非重点")):
        if pattern.search(title):
            return reason
    if pref.has_feedback and (set(item.markets) & {"A股", "港股"} or any(title.startswith(x) for x in pref.rejected)) and not pref.accepts(item):
        return "历史偏好过滤"
    return ""


def plan(engine, view, now):
    groups = defaultdict(list)
    with Session(engine, expire_on_commit=False) as db, db.begin():
        pref = Preferences(db)
        condition = NewsItem.published_at.between(now-timedelta(hours=24), now)
        rows = db.exec(select(NewsItem).where(condition).order_by(
            NewsItem.published_at.desc(), NewsItem.id.desc())).all()
        def indexed(model):
            return {r.news_item_id:r for r in db.exec(select(model).join(
                NewsItem, NewsItem.id==model.news_item_id).where(condition, model.perspective==view))}
        scores, labels, audits = map(indexed, (TrainingScore, Feedback, ScoreAudit))
        def note(i, reason, rep=None):
            a = audits.get(i) or ScoreAudit(news_item_id=i, perspective=view)
            if (a.reason,a.representative) != (reason,rep):
                a.reason,a.representative = reason,rep
                db.add(a)
        for n in rows:
            if n.id not in scores:
                if n.id in labels:
                    continue
                if n.id in audits and audits[n.id].failures >= 3:
                    continue
                why = exclusion(n,pref,view)
                if why:
                    note(n.id,why)
                    continue
            groups[event_key(n)].append(n)
        pending = []
        for members in groups.values():
            rep = next((n for n in members if n.id in scores and
                        not (n.id in audits and audits[n.id].representative)), None)
            if not rep:
                rep = max(members, key=lambda n: (bool(re.search("[一-龥]", n.title)),len(n.title)))
                if rep.id not in scores:
                    pending.append(rep)
                    if rep.id in audits and not audits[rep.id].failures:
                        note(rep.id,"待打分")
            for n in members:
                if n.id == rep.id or n.id in scores:
                    continue
                note(n.id,"同事件",rep.id)
                if rep.id in scores:
                    db.add(TrainingScore(**{**scores[rep.id].model_dump(), "news_item_id":n.id,
                                             "scored_at":datetime.now(UTC)}))
        return len(groups), pending
