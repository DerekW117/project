import re
import json
from datetime import UTC, datetime
from .common import Story, allowed, clean, read


async def fetch(client, name, cfg):
    page = await read(client, cfg["url"])
    rows = []
    match = re.search(r'__NEXT_DATA__\s*=\s*|<script[^>]+id="__NEXT_DATA__"[^>]*>', page.text)
    if not match:
        raise ValueError("无法识别财联社快讯页面")
    data, _ = json.JSONDecoder().raw_decode(page.text[match.end():].lstrip())
    for n in data["props"]["initialState"]["roll_data"]:
        url = n.get("shareurl") or ""
        if allowed(url, cfg["domain"]):
            summary = clean(n.get("brief") or n.get("content"))
            rows.append(Story(name, clean(n.get("title")) or summary.split("。")[0], url, datetime.fromtimestamp(n["ctime"], UTC), summary))
    return rows
