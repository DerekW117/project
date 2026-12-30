"""Single-story historical replay, no live watchlist or writes to calendar."""
import asyncio
from pathlib import Path
from sqlmodel import Session,select
from app.db.connection import database_path,engine_for
from app.db.models import NewsItem
from app.breaking import screen,judge,level,Verdict,key
from app.providers.llm.gateway import Gateway

CASES={"听证":[2190,1601,3299,1614,199,1861],
       "利好":[52377,48158,41511,31960,26032,9551,46388,1509,35193,36309],
       "利空":[59721,48901,46705,46234,45443,52963,58024]}


async def main():
    engine=engine_for(database_path())
    gw=Gateway(engine)
    with Session(engine) as db:
        ordinary=[]
        for term in ["回购股份","股价上涨","传闻"]:
            ordinary.extend(db.exec(select(NewsItem.id).where(NewsItem.title.contains(term))
                                     .order_by(NewsItem.id).limit(10)))
        assert len(set(ordinary))==30
        for group,ids in {**CASES,"普通":ordinary}.items():
            for n in db.exec(select(NewsItem).where(NewsItem.id.in_(ids)).order_by(NewsItem.published_at)):
                if not screen(n):
                    print(group,n.id,"初筛排除")
                    continue
                file=Path(f"data/replay5-{n.id}.json")
                if not file.exists():
                    v=await judge(gw,n,replay=True)
                    file.write_text(v.model_dump_json())
                v=Verdict.model_validate_json(file.read_text())
                print(group,n.id,level(n,v),v.impact,sum(v.points),v.when,v.status,key(n,v),flush=True)


if __name__=="__main__":
    asyncio.run(main())
