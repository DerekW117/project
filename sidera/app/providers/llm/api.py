from datetime import date
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text
from sqlmodel import Session

from . import local
from .gateway import ModelFailure
from .storage import CONFIG, MODELS, BudgetExceeded, entry, save, today, usage, value, write_key


def local_request(request: Request):
    if request.url.hostname not in {"127.0.0.1","localhost","::1","testserver"}:
        raise HTTPException(403, "仅限本机访问")
    if request.method != "GET":
        origin = request.headers.get("origin")
        if request.headers.get("x-sidera-request") != "settings" or (origin and urlsplit(origin).netloc != request.url.netloc):
            raise HTTPException(403, "请从本机设置页操作")


router = APIRouter(prefix="/api", dependencies=[Depends(local_request)])


class Preferences(BaseModel):
    daily_limit: float = Field(ge=0, le=1000000, allow_inf_nan=False)
    tasks: dict[str, str]


class Credential(BaseModel):
    provider: str
    key: SecretStr


class Query(BaseModel):
    task: str
    prompt: str = Field(min_length=1, max_length=20000)


@router.get("/settings")
def settings(request: Request):
    with Session(request.app.state.engine) as db:
        models = []
        for provider, cfg in MODELS.items():
            saved = entry(db, "key."+provider)
            ready = bool(local.files()) if provider == "qwen" else bool(saved and saved.encrypted_value)
            models.append(dict(id=provider,name=cfg["label"],model=cfg["model"],available=ready,
                               last_four=saved.last_four if saved else None))
        limit = float(value(db, "daily_limit", "1"))
        spent = sum(m["cost"] for m in usage(db, today()))
        return dict(models=models,tasks={t:value(db, "task."+t, p) for t,p in CONFIG["tasks"].items()},
                    daily_limit=limit, spent=spent, paused=spent >= limit)


@router.put("/settings")
def update(request: Request, prefs: Preferences):
    if set(prefs.tasks) != set(CONFIG["tasks"]) or not all(p in MODELS for p in prefs.tasks.values()):
        raise HTTPException(422, "无法识别任务或模型")
    with Session(request.app.state.engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        save(db, "daily_limit", str(prefs.daily_limit))
        for task, provider in prefs.tasks.items():
            save(db, "task."+task, provider)
        db.commit()
    return {"ok":True}


@router.put("/settings/keys")
def store_key(request: Request, credential: Credential):
    secret = credential.key.get_secret_value().strip()
    if credential.provider not in MODELS or credential.provider == "qwen" or not 8 <= len(secret) <= 4096:
        raise HTTPException(422, "请选择云端模型并输入完整密钥")
    try:
        write_key(request.app.state.engine, credential.provider, secret)
    except Exception:
        raise HTTPException(503, "保存失败，请确认本机登录钥匙串已解锁并允许访问") from None
    return {"last_four":secret[-4:]}


async def run(request, task, prompt, exact=None):
    try:
        return await request.app.state.gateway.run(task, prompt, exact)
    except BudgetExceeded as exc:
        raise HTTPException(429, str(exc)) from None
    except ModelFailure as exc:
        raise HTTPException(503, str(exc)) from None


@router.post("/settings/test/{provider}")
async def test_connection(request: Request, provider: str):
    if provider not in MODELS:
        raise HTTPException(404, "未知模型")
    return await run(request, "connection_test", "请只回答：连接成功", provider)


@router.post("/models/run")
async def ask(request: Request, query: Query):
    if query.task not in CONFIG["tasks"]:
        raise HTTPException(422, "未知任务")
    return await run(request, query.task, query.prompt)


@router.get("/usage")
def daily_usage(request: Request, day: date | None = None):
    with Session(request.app.state.engine) as db:
        day = day or today()
        return {"day":day,"models":usage(db, day)}


class VaultPreferences(BaseModel):
    path: str
    enabled: bool


@router.get("/settings/obsidian")
def get_vault(request: Request):
    from app.obsidian import preferences
    with Session(request.app.state.engine) as db:
        return preferences(db)


@router.put("/settings/obsidian")
def set_vault(request: Request, prefs: VaultPreferences):
    from app.obsidian import vault
    path = prefs.path.strip()
    if prefs.enabled:
        try:
            path = str(vault(path))
        except (ValueError, OSError) as exc:
            raise HTTPException(422, str(exc)) from exc
    with Session(request.app.state.engine) as db, db.begin():
        save(db, "obsidian.path", path)
        save(db, "obsidian.enabled", "1" if prefs.enabled else "0")
    return {"path": path, "enabled": prefs.enabled}
