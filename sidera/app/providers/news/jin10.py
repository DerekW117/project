import re
import json
from datetime import datetime
from app.providers.market.calendar import BJ
from .common import Story, clean, read


async def fetch(client, name, cfg):
    page = await read(client, cfg["url"])
    rows = []
    items = json.loads(re.sub(r"^\s*var newest\s*=\s*", "", page.text).strip().rstrip(";"))
    for n in items:
        d = n["data"]
        if n["type"] == 0 and not d.get("vip_title"):
            summary = clean(d.get("content"))
            rows.append(Story(name, clean(d.get("title")) or summary.split("。")[0],
                              f"https://flash.jin10.com/detail/{n['id']}", datetime.fromisoformat(n["time"]).replace(tzinfo=BJ), summary))
    return rows
