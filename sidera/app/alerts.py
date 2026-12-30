"""Local calendar lifecycle and opt-in delivery. No replay invokes the sender."""
from datetime import UTC, datetime, timedelta, time, date
from pathlib import Path
import hashlib
import re
import httpx
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlmodel import Session,select
from .breaking import judge,key,level,stamp,screen,CHANGE,ModelFailure,BudgetExceeded,BJ
from .db.models import CalendarEvent,Feedback,NewsItem,Source,Watchlist
from .event_search import ORIGIN,HEADERS
from .markets import preferred
from .providers.llm.api import local_request
from .providers.llm.storage import save,value
from .training.pool import event_key, normalized

router=APIRouter()
SWITCH="breaking.push"
# Only relationships explicitly recorded by the owner in watchlist notes.
def targets(db):
    names=[]
    for w in db.exec(select(Watchlist)):
        names.extend([w.name,w.symbol])
        for related in re.findall(r"(?:核心供应商|核心客户)[：:]([^\n；;]+)",w.notes):
            names.extend(re.split("[，、,]",related))
    return [s.strip() for s in names if s.strip()]


def fingerprint(n):
    detail = (CHANGE.findall(n.title),re.findall(r"\d+月\d+日",n.title))
    return "breaking.seen."+hashlib.sha256(str((event_key(n),detail)).encode()).hexdigest()


def record(db,n,v):
    k=key(n,v)
    row=db.exec(select(CalendarEvent).where(CalendarEvent.alert_key==k)).first()
    source=db.get(Source,n.source_id)
    at=stamp(n)
    when=date.fromisoformat(v.when) if v.when else at.date()
    if row:
        old=row.alert_data
        if normalized(row.title)==normalized(n.title):
            return
        if old["time"]>=at.isoformat():
            return
        if not v.when and v.status=="待定":
            when=row.starts_at.replace(tzinfo=UTC).astimezone(BJ).date()
        if (old["date"],old["status"],old["impact"],row.kind)==(str(when),v.status,v.impact,level(n,v)) and not CHANGE.search(n.title):
            return
    else:
        row=CalendarEvent(alert_key=k)
    row.starts_at=datetime.combine(when,time.min,BJ).astimezone(UTC)
    row.kind=level(n,v)
    row.symbols=v.stocks
    row.title=n.title
    row.confirmed=v.status not in ("待定","取消") and v.points[-1]==2
    row.source=n.url
    row.alert_data=dict(time=at.isoformat(),date=str(when),status=v.status,impact=v.impact,
                        why=v.why,stocks=v.stocks,source=source.name if source else "",
                        news=n.id,group=screen(n) or "其他",points=v.points,closed=False,
                        due=bool(v.when and when>at.date() and v.status!="取消"))
    db.add(row)


def feed(db,now):
    out=[]
    for row in db.exec(select(CalendarEvent).where(CalendarEvent.alert_key.is_not(None))
                       .order_by(CalendarEvent.starts_at.desc())):
        a=row.alert_data
        if a["closed"] or row.kind=="隐藏":
            continue
        future=a["date"]>str(now.date()) and a["status"]!="取消"
        start=datetime.fromisoformat(a["time"])
        if a["due"]:
            start=max(start,datetime.combine(date.fromisoformat(a["date"]),time.min,BJ))
        if not future and start<=now-timedelta(days=3):
            continue
        out.append(dict(**a,id=row.id,title=row.title,kind=row.kind,url=row.source,
                        banner=row.kind=="突发" and not future))
    return sorted(out,key=lambda a:a["time"],reverse=True)


async def push(items):
    token=(Path.home()/".config/sidera-agent/pushplus-token").read_text().strip()
    content="\n".join(f"{x['impact']} · {x['title']}\n{x['why']} {x['source']} {x['time']}" for x in items)
    async with httpx.AsyncClient(timeout=12) as client:
        result=await client.post("https://www.pushplus.plus/send",json=dict(
            token=token,channel="wechat",template="txt",title="Sidera 突发提醒",content=content))
        result.raise_for_status()
        if result.json().get("code")!=200:
            raise RuntimeError("未受理")


async def deliver(engine,now):
    with Session(engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        if value(db,SWITCH,"off")!="on":
            return
        counter="breaking.sent."+str(now.date())
        count=int(value(db,counter,"0"))
        if count>=5:
            return
        items=[]
        for row in db.exec(select(CalendarEvent).where(CalendarEvent.kind=="突发",
                                                       CalendarEvent.alert_key.is_not(None))):
            a=row.alert_data
            if a["closed"] or (a["date"]>str(now.date()) and a["status"]!="取消"):
                continue
            if not a.get("sent") and ((a["due"] and a["date"]==str(now.date())) or datetime.fromisoformat(a["time"])>=now-timedelta(days=3)):
                items.append(dict(**a,title=row.title))
                row.alert_data={**a,"sent":"reserved"}
                db.add(row)
        if not items:
            return
        save(db,counter,str(count+1))
        db.commit()
    await push(items)
    with Session(engine) as db,db.begin():
        for row in db.exec(select(CalendarEvent).where(CalendarEvent.alert_key.is_not(None))):
            if row.alert_data["news"] in {x["news"] for x in items}:
                row.alert_data={**row.alert_data,"sent":"accepted"}
                db.add(row)


async def scan(engine,gateway):
    now=datetime.now(BJ)
    with Session(engine) as db:
        watch=targets(db)
        rows=db.exec(select(NewsItem).where(NewsItem.fetched_at>=now.astimezone(UTC)-timedelta(hours=2),
            NewsItem.published_at.between(now.astimezone(UTC)-timedelta(hours=24),now.astimezone(UTC)))
            .order_by(NewsItem.published_at)).all()
    await deliver(engine,now)
    for n in rows:
        if not screen(n,watch):
            continue
        name=fingerprint(n)
        with Session(engine) as db:
            if value(db,name,""):
                continue
        try:
            verdict=await judge(gateway,n,watch)
        except BudgetExceeded:
            break
        except ModelFailure:
            continue
        with Session(engine) as db,db.begin():
            record(db,n,verdict)
            save(db,name,"done")
    await deliver(engine,now)


@router.api_route("/api/calendar/alerts",methods=["OPTIONS","POST"])
async def alerts(request:Request):
    if request.url.hostname!="127.0.0.1" or request.headers.get("origin") not in (ORIGIN,"http://127.0.0.1:8765"):
        raise HTTPException(403)
    if request.method=="OPTIONS":
        return JSONResponse({},headers=HEADERS)
    if request.headers.get("x-sidera-calendar")!="1":
        raise HTTPException(403)
    body=await request.json()
    with Session(request.app.state.engine) as db,db.begin():
        if body.get("id"):
            row=db.get(CalendarEvent,body["id"])
            if not row or not row.alert_data:
                raise HTTPException(404)
            if body.get("action")=="关闭":
                row.alert_data={**row.alert_data,"closed":True}
                db.add(row)
            elif body.get("action") in ("有用","没用"):
                n=db.get(NewsItem,row.alert_data["news"])
                view=preferred(n.markets)
                if not db.exec(select(Feedback).where(Feedback.news_item_id==n.id,Feedback.perspective==view)).first():
                    db.add(Feedback(news_item_id=n.id,perspective=view,label=body["action"],
                                    provenance="derek",created_at=datetime.now(UTC)))
                row.alert_data={**row.alert_data,"vote":body["action"]}
                db.add(row)
        return JSONResponse(feed(db,datetime.now(BJ)),headers=HEADERS)


@router.api_route("/api/alerts/live",methods=["GET","PUT"],dependencies=[Depends(local_request)])
@router.api_route("/api/alerts/switch",methods=["GET","PUT"],dependencies=[Depends(local_request)])
async def switch(request:Request):
    setting="breaking.live" if request.url.path.endswith("/live") else SWITCH
    with Session(request.app.state.engine) as db,db.begin():
        if request.method=="PUT":
            save(db,setting,"on" if (await request.json()).get("enabled") is True else "off")
        return {"enabled":value(db,setting,"off")=="on"}
