"""Send the training milestone through the existing personal PushPlus binding."""
import time
from pathlib import Path

import httpx
from sqlalchemy import func, text
from sqlmodel import Session, select

from app.db.models import Feedback
from app.providers.llm.storage import save, value

TARGET = 300
TITLE = "已可开始 P6b 排序模型训练"
STATE = "training.pushplus.300"


async def send_reminder(perspective):
    token = (Path.home() / ".config/sidera-agent/pushplus-token").read_text().strip()
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.post("https://www.pushplus.plus/send", json={
            "token": token, "channel": "wechat", "title": perspective + " · " + TITLE,
            "content": f"Sidera {perspective} 训练工作台累计标注已达到 300 条。",
        })
        response.raise_for_status()
        if response.json().get("code") != 200:
            raise RuntimeError("PushPlus 未受理训练提醒")


async def notify_ready(engine, perspective="美股"):
    key = STATE if perspective == "美股" else STATE + ".cn"
    with Session(engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        state = value(db, key, "0")
        if state == "accepted" or float(state) > time.time():
            return
        if db.exec(select(func.count(Feedback.id)).where(Feedback.perspective == perspective)).one() < TARGET:
            return
        # Recover interrupted deliveries after the lease expires.
        save(db, key, str(time.time() + 300))
        db.commit()
    await send_reminder(perspective)
    with Session(engine) as db, db.begin():
        save(db, key, "accepted")
