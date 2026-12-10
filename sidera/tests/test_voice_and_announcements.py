import asyncio
import io
import wave
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.providers.news.cls import article_id, subject
from app.training import voice


def test_financial_dictation_uses_turbo_locally(monkeypatch):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1,2,16000,0,"NONE","not compressed"))
        wav.writeframes(b"\x10\x01" * 16000)
    def invoke(args, **opts):
        assert args[args.index("-m")+1].endswith("/ggml-large-v3-turbo-q5_0.bin")
        assert args[args.index("-l")+1] == "zh"
        assert "简体中文" in args[args.index("--prompt")+1]
        Path(args[args.index("-of")+1]+".txt").write_text("存储芯片")
    monkeypatch.setattr(voice.subprocess, "run", invoke)
    assert voice.transcribe(buf.getvalue()) == "存储芯片"


def test_announcement_with_timestamp_and_original_link():
    page = """<li><a href="/share/article/123?os=web"><span>公司签约</span></a>
    <div class="subject-list-text-content">合同公告</div><div data-ctime="1700000000"></div></li>
    <li><a href="/share/article/124"><span>缺发布时间</span></a></li>"""
    async def fetch():
        transport = httpx.MockTransport(lambda _:httpx.Response(200,text=page))
        async with httpx.AsyncClient(transport=transport) as client:
            url="https://api3.cls.cn/share/subject/1555"
            return await subject(client,"财联社",{"domain":"cls.cn"},url)
    item, = asyncio.run(fetch())
    assert (item.title,item.summary,item.time)==("公司签约","合同公告",datetime.fromtimestamp(1700000000,UTC))
    assert article_id(item.url) == article_id("https://m.cls.cn/detail/123?os=web") == "123"
