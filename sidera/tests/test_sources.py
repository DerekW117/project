import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from app.providers.news import zaobao
from app.providers.news.common import rss, sources


def run(handler, coro_for):
    async def probe():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            return await coro_for(client)
    return asyncio.run(probe())


def test_whitelist_lists_investing_and_zaobao():
    registry = sources()
    assert registry["英为财情"]["adapter"] == "rss" and registry["英为财情"]["domain"] == "cn.investing.com"
    assert registry["联合早报"]["adapter"] == "zaobao" and registry["联合早报"]["domain"] == "zaobao.com.sg"


def test_investing_naive_pubdate_is_utc():
    payload = """<rss version="2.0"><channel><title>所有资讯</title>
    <item><title>富时100指数在创纪录高位附近徘徊</title><pubDate>2026-12-10 08:20:49</pubDate>
    <link>https://cn.investing.com/news/stock-market-news/article-3708242</link></item>
    <item><title>外站</title><pubDate>2026-12-10 08:20:49</pubDate><link>https://investing.com.evil.test/1</link></item>
    </channel></rss>"""
    cfg = sources()["英为财情"]
    rows = run(lambda _: httpx.Response(200, text=payload), lambda c: rss(c, "英为财情", cfg))
    assert [r.title for r in rows] == ["富时100指数在创纪录高位附近徘徊"]
    assert rows[0].time == datetime(2026, 12, 10, 8, 20, 49, tzinfo=UTC)


LISTING = """<a href="/finance/world/story20261210-1">a</a><a href="/finance/world/story20261210-1">dup</a>
<a href="/finance/singapore/story20261210-2">b</a><a href="/finance/world/story20261210-3">c</a>
<a href="/news/china/story20261210-9">not finance</a>"""


def article(title, stamp=None):
    date = f'<script type="application/ld+json">{{"datePublished": "{stamp}"}}</script>' if stamp else ""
    return f'<html><head><meta property="og:title" content="{title}"><meta property="og:description" content="摘要">{date}</head></html>'


def test_zaobao_keeps_dated_finance_stories_in_domain():
    cfg = sources()["联合早报"]
    seen = []

    def handler(request):
        path = request.url.path
        seen.append(path)
        if path == "/finance":
            return httpx.Response(200, text=LISTING)
        if path.endswith("-1"):
            return httpx.Response(200, text=article("星展联手两菲银行", "2026-12-10T16:00:59+08:00"))
        if path.endswith("-2"):
            return httpx.Response(200, text=article("没有发布时间"))
        if request.url.host == "elsewhere.test":
            return httpx.Response(200, text=article("跳到外站", "2026-12-10T16:00:59+08:00"))
        return httpx.Response(302, headers={"Location": "https://elsewhere.test/x"})

    rows = run(handler, lambda c: zaobao.fetch(c, "联合早报", cfg))
    assert [(r.title, r.summary) for r in rows] == [("星展联手两菲银行", "摘要")]
    assert rows[0].time == datetime(2026, 12, 10, 8, 0, 59, tzinfo=UTC)
    assert seen.count("/finance/world/story20261210-1") == 1 and "/news/china/story20261210-9" not in seen


def test_zaobao_without_dated_stories_reports_gap():
    cfg = sources()["联合早报"]
    with pytest.raises(ValueError):
        run(lambda r: httpx.Response(200, text=LISTING if r.url.path == "/finance" else article("无时间")),
            lambda c: zaobao.fetch(c, "联合早报", cfg))
