"""Offline P6b exam. No gateway, activation, database writes or scheduled jobs."""
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from sqlmodel import Session, select
from app.db.connection import database_path, engine_for
from app.db.models import Feedback, NewsItem, TrainingScore, Watchlist
from app.training.pool import event_key
from app.training.preferences import normalized, topic
from app.providers.llm.storage import BJ

DS = "deepseek-flash"
LOCAL = "qwen-local"


def prior(f, score):
    if score and score.scored_at < f.created_at and score.model in (DS, LOCAL):
        return score.model, score.importance
    return None, None


def samples(db, view):
    watches = db.exec(select(Watchlist)).all()
    labels = db.exec(select(Feedback, NewsItem).join(NewsItem, NewsItem.id == Feedback.news_item_id)
                     .where(Feedback.perspective == view).order_by(Feedback.created_at, Feedback.id)).all()
    for f,n in labels:
        model, prediction = prior(f, db.get(TrainingScore, (n.id, view)))
        watched = any(w.added_at < f.created_at and w.symbol in n.symbols for w in watches)
        yield dict(id=n.id, at=f.created_at, title=n.title, label=f.label, rating=f.rating or 1,
                   model=model, prediction=prediction, key=event_key(n), event=f.event_id or n.cluster_id,
                   source=n.source_id, hour=n.published_at.astimezone(BJ).hour, watched=watched,
                   markets=n.markets, view=view, text=n.title+" "+n.summary[:350])


def unique(rows):
    """Transitive union; keep the earliest annotation of each component."""
    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    keys = {}
    titles = []
    for i,r in enumerate(rows):
        title = normalized(r["title"])
        tags = [("key", r["key"])]
        if title:
            tags.append(("title",title))
        if r["event"]:
            tags.append(("event",r["event"]))
        if topic(r["title"]):
            tags.append(("topic",topic(r["title"])))
        release = re.search(r"美国(?:\d{4}年)?(\d{1,2}月)(?:核心)?(PCE|PPI|CPI|非农|ADP)",r["title"],re.I)
        if release:
            tags.append(("release",r["at"].year,release[1],release[2].upper()))
        for tag in tags:
            parent[root(i)] = root(keys.setdefault(tag,i))
        if len(title) >= 12:
            matcher = SequenceMatcher(None,"",title,autojunk=False)
            for j,old in enumerate(titles):
                matcher.set_seq1(old)
                if matcher.real_quick_ratio() >= .82 and matcher.quick_ratio() >= .82 and matcher.ratio() >= .82:
                    parent[root(i)] = root(j)
        titles.append(title)
    seen = set()
    for i,r in enumerate(rows):
        if root(i) not in seen:
            seen.add(root(i))
            yield r


def relevance(r):
    return 0 if r["label"] == "没用" else 5 if r["label"] == "应该排更前" else min(4,r["rating"])


def split(rows, start, stop):
    cut = int(len(rows)*start)
    test = rows[cut:int(len(rows)*stop)]
    return [r for r in rows[:cut] if r["at"] < test[0]["at"]], test


def fit(train, test, output=None):
    import lightgbm as lgb
    from sklearn.feature_extraction.text import HashingVectorizer
    from scipy.sparse import hstack
    import numpy as np

    def features(rows):
        vec = HashingVectorizer(analyzer="char", ngram_range=(2,3), alternate_sign=False,
                                n_features=16384, norm="l2")
        meta = HashingVectorizer(analyzer="word", token_pattern=r"\S+", alternate_sign=False,
                                 n_features=256, norm=None)
        return hstack([vec.transform(r["text"] for r in rows),
                       meta.transform(f'{r["view"]} source{r["source"]} {" ".join(r["markets"])}' for r in rows),
                       np.array([[r["hour"],float(r["watched"])] for r in rows])],format="csr")

    # Chronological blocks approximate the size of candidate lists.
    groups = [len(block) for block in np.array_split(np.arange(len(train)),max(1,len(train)//30))]
    data = lgb.Dataset(features(train),label=[relevance(r) for r in train],group=groups)
    params = dict(objective="lambdarank",metric="ndcg",ndcg_eval_at=[10],num_leaves=7,
                  min_data_in_leaf=5,min_data_in_bin=2,learning_rate=.06,num_threads=1,
                  seed=42,deterministic=True,force_col_wise=True,verbosity=-1)
    model = lgb.train(params,data,num_boost_round=45)
    if output:
        model.save_model(str(output))
    return model.predict(features(test), num_threads=1).tolist()


def metrics(rows, scores):
    from scipy.stats import spearmanr
    truth = [relevance(r) for r in rows]
    rho = None
    if len(set(scores)) > 1 and len(set(truth)) > 1:
        rho = round(float(spearmanr(truth,scores).statistic),3)
    order = sorted(range(len(rows)),key=lambda i:(-scores[i],rows[i]["id"]))
    labels = Counter(rows[i]["label"] for i in order[:10])
    return dict(n=len(rows), useful=labels["有用"], higher=labels["应该排更前"],
                missed=sum(truth[i]>=4 for i in order[10:]), important=sum(t>=4 for t in truth),rho=rho)


def evaluate(rows, start, stop, output=None):
    train,test = split(rows,start,stop)
    scores = fit(train,test,output)
    results = dict(train=len(train),all=metrics(test,scores))
    for model in [DS,LOCAL]:
        subset = [i for i,r in enumerate(test) if r["model"] == model]
        matched = [test[i] for i in subset]
        results[model] = dict(candidate=metrics(matched,[scores[i] for i in subset]),
                              prior=metrics(matched,[r["prediction"] for r in matched]))
    return results


def main():
    engine = engine_for(database_path())
    dest = database_path().parent/"p6b"
    dest.mkdir(exist_ok=True)
    with Session(engine) as db:
        for view in ["美股","中国市场"]:
            raw = list(samples(db,view))
            rows = list(unique(raw))
            result = dict(raw=len(raw),labels=Counter(r["label"] for r in raw),
                          baseline=Counter(r["model"] or "none" for r in raw),events=len(rows),
                          exam=evaluate(rows,.7,1,dest/(view+".txt")),
                          folds=[evaluate(rows,a,b) for a,b in [(.25,.4),(.4,.55),(.55,.7)]])
            (dest/(view+".json")).write_text(json.dumps(result,ensure_ascii=False,indent=2))
            print(view,result["events"],result["exam"])


if __name__ == "__main__":
    main()
