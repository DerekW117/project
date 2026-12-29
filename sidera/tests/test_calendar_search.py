import asyncio
from types import SimpleNamespace
import pytest
from app import event_search as cal


@pytest.mark.parametrize("available,fail,expected",[(False,False,["qwen"]),(True,True,["deepseek","qwen"]),(True,False,["deepseek"])])
def test_event_providers(monkeypatch,available,fail,expected):
    events=[dict(title="华为将于1月2日召开大会", date="2027-01-02")]
    monkeypatch.setattr(cal,"candidates",lambda *_: events)
    calls=[]
    async def balance(_):
        return available
    monkeypatch.setattr(cal,"available",balance)
    async def attempt(provider,*args):
        calls.append(provider)
        if provider=="deepseek" and fail:
            raise cal.httpx.TimeoutException("test")
        return {"text":"[0,0,90]"}
    assert asyncio.run(cal.search(None,SimpleNamespace(attempt=attempt)))["events"]==events
    assert calls==expected


def test_reject_other_origins():
    with pytest.raises(cal.HTTPException) as exc:
        asyncio.run(cal.calendar(SimpleNamespace(url=SimpleNamespace(hostname="127.0.0.1"),headers={"origin":"https://other.invalid"})))
    assert exc.value.status_code==403


def test_local_calendar_requires_click_and_rejects_external_hosts():
    def req(host):
        return SimpleNamespace(url=SimpleNamespace(hostname=host))
    page = cal.calendar_page(req("127.0.0.1"))
    assert "btn.onclick" in page.body.decode()
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    with pytest.raises(cal.HTTPException):
        cal.calendar_page(req("example.org"))
