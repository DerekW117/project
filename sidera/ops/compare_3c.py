"""One authorized paired comparison. Run once with python -m ops.compare_3c."""
import asyncio
import fcntl
import json
from pathlib import Path
from sqlalchemy import text
from sqlmodel import Session, select
from app.db.connection import database_path, engine_for
from app.db.models import NewsItem
from app.providers.llm.gateway import Gateway, score_prefix
from app.providers.llm.meter import origin
from app.providers.llm.storage import CONFIG, MODELS, cost
from app.training.scoring import batch_prompt, examples, judgments, unlabelled
from app.training.pool import event_key

OLD = ("\n用户的人工标注。按其中体现的偏好打分：与「没用」同类的新闻（同一类地区、行业、公司规模或题材）给 1–2 分，"
       "与「有用」「应该排更前」同类的给高分，有理由时以理由为准。\n")


async def main():
    engine = engine_for(database_path())
    gateway = Gateway(engine)
    output = Path("data/paired3c.json")
    with Path("data/compare3c.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        results = json.loads(output.read_text()) if output.exists() else {}
        seen = set()
        for view, key in (("美股","news_score"), ("中国市场","news_score_cn")):
            with Session(engine) as db:
                rows = db.exec(select(NewsItem).where(unlabelled(view)).order_by(
                    NewsItem.published_at.desc(),NewsItem.id.desc()).limit(500)).all()
            items = []
            for row in rows:
                if event_key(row) not in seen and (view == "美股" or set(row.markets) & {"A股","港股","全球"}):
                    seen.add(event_key(row))
                    items.append(row)
                    if len(items) == 24:
                        break
            if len(items) != 24:
                raise ValueError("insufficient items")
            rule = CONFIG["task_guidance"][key]
            sample = examples(engine, view, preserve_baseline=view == "中国市场")
            for i in range(0,24,8):
                batch = items[i:i+8]
                news = batch_prompt(batch,view)
                for variant, prompt in (("old",rule+"\n\n"+news+OLD+sample),
                                        ("new",score_prefix(rule,sample)+news)):
                    name = f"compare3c.{view}.{i}.{variant}"
                    if name in results:
                        if results[name]["ids"] != [n.id for n in batch]:
                            raise ValueError("sample changed")
                        continue
                    with Session(engine) as db:
                        spent = db.execute(text("select coalesce(sum(cost),0) from llm_call where origin like 'compare3c.%'")).scalar()
                    if spent + cost(MODELS["deepseek"],len(prompt.encode())+128,1024) > .20:
                        raise RuntimeError("comparison cap")
                    origin.set(name)
                    reply = await gateway.attempt("deepseek",prompt,"news_score",1024)
                    ids = [n.id for n in batch]
                    scores = judgments(reply["text"],ids)
                    results[name] = dict(ids=ids,scores={j:v.importance for j,v in scores.items()})
                    output.write_text(json.dumps(results))
                    print(name,len(scores),flush=True)


if __name__ == "__main__":
    asyncio.run(main())
