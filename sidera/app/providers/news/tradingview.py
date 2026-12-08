from datetime import UTC, datetime
from urllib.parse import urljoin
from .common import Story, clean, read


async def fetch(client, name, cfg, registry):
    page = await read(client, cfg["url"])
    rows = []
    publishers = {v["provider"]: k for k, v in registry.items() if "provider" in v}
    for n in page.json():
        publisher = publishers.get(n.get("provider", "").lower())
        path = n.get("storyPath") or ""
        if publisher and path.startswith("/news/") and (cfg["provider"] == "tradingview" or publisher == name):
            rows.append(Story(publisher, clean(n["title"]), urljoin("https://www.tradingview.com", path),
                              datetime.fromtimestamp(n["published"], UTC), language="en"))
    return rows
