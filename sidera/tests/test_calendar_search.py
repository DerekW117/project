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
