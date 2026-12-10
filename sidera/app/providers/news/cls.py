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


def article_id(url):
    """Article identity is independent of the share client's tracking parameters."""
    from urllib.parse import urlsplit
    if allowed(url, "cls.cn"):
        match = re.fullmatch(r"/(?:share/article|detail)/(\d+)/?", urlsplit(url).path)
        if match:
            return match[1]
    return None


async def subject(client, name, cfg, url):
    page = await read(client, url)
    if not allowed(str(page.url), cfg["domain"]):
        raise ValueError("财联社栏目跳转到白名单以外")
    stories = []
    for item in re.findall(r"<li\b[^>]*>(.*?)</li>", page.text, re.S | re.I):
        article = re.search(r'<a\b[^>]*href="/share/article/(\d+)[^"]*"[^>]*>\s*<span[^>]*>(.*?)</span>', item, re.S)
        stamp = re.search(r'\bdata-ctime="(\d+)"', item)
        if article and stamp:
            summary = re.search(r'<div class="subject-list-text-content">(.*?)</div>', item, re.S)
            stories.append(Story(name, clean(article[2]), f"https://api3.cls.cn/share/article/{article[1]}",
                                 datetime.fromtimestamp(int(stamp[1]), UTC), clean(summary[1]) if summary else ""))
    if not stories:
        raise ValueError("财联社栏目未提供可核验的原稿与发布时间")
    return stories
