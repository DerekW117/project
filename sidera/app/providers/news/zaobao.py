"""Read finance story links and original publication dates from Zaobao."""
import asyncio
import re
from datetime import datetime
from urllib.parse import urljoin


from .common import Story, allowed, read
from .discovery import ArticleMetadata


async def fetch(client, name, cfg):
    listing = await read(client, cfg["url"])
    paths = dict.fromkeys(re.findall(r'href="(/finance/[a-z-]+/story\d+-\d+)"', listing.text))
    limit = asyncio.Semaphore(4)

    async def article(path):
        async with limit:
            page = await read(client, urljoin(cfg["url"], path))
        if not allowed(str(page.url), cfg["domain"]):
            return None
        meta = ArticleMetadata()
        meta.feed(page.text)
        stamp = re.search(r'"datePublished"\s*:\s*"([^"]+)"', page.text)
        title = meta.values.get("og:title")
        if stamp and title:
            when = datetime.fromisoformat(stamp[1])
            if when.tzinfo:
                return Story(name, title, str(page.url), when, meta.values.get("og:description") or "")
        return None

    results = await asyncio.gather(*(article(p) for p in paths), return_exceptions=True)
    stories = [r for r in results if isinstance(r, Story)]
    if not stories:
        raise ValueError("联合早报财经页未取得带原文发布时间的报道")
    return stories
