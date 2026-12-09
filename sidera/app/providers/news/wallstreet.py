from datetime import UTC, datetime

from .common import Story, allowed, clean, read


async def lives(client, name, cfg, channel, since, before=None):
    result = []
    params = {"channel": channel, "limit": 100}
    if before:
        params["cursor"] = int(before.timestamp())
    for _ in range(30):
        data = (await read(client, cfg["lives"], **params)).json()["data"]
        items = data["items"]
        for n in items:
            url = n.get("uri") or ""
            if n.get("is_priced") or not allowed(url, cfg["domain"]):
                continue
            summary = clean(n.get("content_text") or n.get("content"))
            title = clean(n.get("title")) or summary.split("。")[0]
            result.append(Story(name, title, url, datetime.fromtimestamp(n["display_time"], UTC), summary))
        cursor = data.get("next_cursor")
        if not items or not cursor or cursor == params.get("cursor") or items[-1]["display_time"] < since.timestamp():
            break
        params["cursor"] = cursor
    return result
