from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import yaml
from cryptography.fernet import Fernet
from sqlalchemy import func, text
from sqlmodel import Session, select

from .meter import flash_cost, origin
from app.db.connection import ROOT
from app.db.models import LLMCall, Setting

CONFIG = yaml.safe_load((ROOT / "config/models.yaml").read_text())
MODELS = CONFIG["providers"]
BJ = ZoneInfo("Asia/Shanghai")


def entry(db, name):
    return db.exec(select(Setting).where(Setting.name == name)).first()


def value(db, name, default):
    row = entry(db, name)
    return row.value if row else default


def save(db, name, val):
    row = entry(db, name) or Setting(name=name)
    row.value = val
    db.add(row)


def cipher(create=False):
    # Select the native backend explicitly. Never fall back to a plaintext keyring.
    from keyring.backends.macOS import Keyring
    ring = Keyring()
    account = "api-key-encryption-v1"
    key = ring.get_password("Sidera Backend", account)
    if not key and create:
        key = Fernet.generate_key().decode()
        ring.set_password("Sidera Backend", account, key)
    if not key:
        raise RuntimeError("找不到原有的钥匙串主密钥")
    return Fernet(key.encode())


def write_key(engine, provider, secret):
    with Session(engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        row = entry(db, "key." + provider) or Setting(name="key." + provider)
        has_ciphertext = db.exec(select(Setting.id).where(Setting.encrypted_value.is_not(None)).limit(1)).first()
        row.encrypted_value = cipher(create=has_ciphertext is None).encrypt(secret.encode())
        row.last_four = secret[-4:]
        db.add(row)
        db.commit()


def cloud_key(engine, provider):
    with Session(engine) as db:
        row = entry(db, "key." + provider)
        if row is None or not row.encrypted_value:
            raise RuntimeError("尚未保存 API Key")
        return cipher().decrypt(row.encrypted_value).decode()


def today():
    return datetime.now(BJ).date()


def usage(db, day: date):
    start = datetime.combine(day, time.min, BJ).astimezone(UTC)
    stmt = select(LLMCall.model, func.count(LLMCall.id), func.sum(LLMCall.cost),
                  func.sum(LLMCall.input_tokens), func.sum(LLMCall.output_tokens)).where(
        LLMCall.called_at >= start, LLMCall.called_at < start + timedelta(days=1)).group_by(LLMCall.model)
    return [{"model":m,"calls":n,"cost":usd,"input":i,"output":o} for m,n,usd,i,o in db.exec(stmt)]


class BudgetExceeded(Exception):
    pass


def cost(cfg, inputs, outputs):
    return (inputs * cfg["input_rate"] + outputs * cfg["output_rate"]) / 1_000_000


def daily_budget(db, day):
    spent = sum(x["cost"] for x in usage(db, day))
    return float(value(db, "daily_limit", "1")), spent


def released_budget(at, limit):
    """Release 30 minutes up front, then accrue by Beijing wall time."""
    local = at.astimezone(BJ)
    seconds = (local - datetime.combine(local.date(), time.min, BJ)).total_seconds()
    return limit * 0.5 * min(1.0, (seconds + 1800) / 86400)


def check_training_budget(db, at, limit, spent, ceiling):
    day = at.astimezone(BJ).date()
    # Both markets and all outstanding reservations share one Beijing-day cap.
    start = datetime.combine(day, time.min, BJ).astimezone(UTC)
    scores = db.exec(select(func.sum(LLMCall.cost)).where(
        LLMCall.task == "news_score", LLMCall.called_at >= start,
        LLMCall.called_at < start + timedelta(days=1))).one() or 0
    remaining = min(limit - spent, released_budget(at, limit) - scores)
    if remaining <= 0 or ceiling > remaining:
        raise BudgetExceeded("当前已释放的训练额度或总预算不足，已暂停打分")
    return remaining


def reserve(engine, task, provider, prompt, max_tokens):
    cfg = MODELS[provider]
    # UTF-8 byte length bounds text token count; allow for the one-message envelope.
    ceiling = cost(cfg, len(prompt.encode()) + 128, max_tokens)
    with Session(engine) as db:
        db.exec(text("BEGIN IMMEDIATE"))
        at = datetime.now(UTC)
        day = at.astimezone(BJ).date()
        limit, spent = daily_budget(db, day)
        if task=="breaking" and provider!="qwen":
            start = datetime.combine(day,time.min,BJ).astimezone(UTC)
            used = db.exec(select(func.sum(LLMCall.cost)).where(
                LLMCall.task=="breaking", LLMCall.called_at>=start,
                LLMCall.called_at<start+timedelta(days=1))).one() or 0
            if used+ceiling>limit*.2:
                raise BudgetExceeded("突发额度用尽")
            if (origin.get() or "").startswith("replay5."):
                total = db.exec(select(func.sum(LLMCall.cost)).where(LLMCall.origin.like("replay5.%"))).one() or 0
                if total+ceiling>.30:
                    raise BudgetExceeded("回放预算用尽")
        if task == "news_score":
            check_training_budget(db, at, limit, spent, ceiling)
        if provider != "qwen" and (spent >= limit or spent + ceiling > limit):
            raise BudgetExceeded("今日剩余额度不足，已暂停本次云端调用")
        row = LLMCall(origin=origin.get() or task, task=task,model=cfg["model"],called_at=at,input_tokens=0,output_tokens=0,cost=ceiling,
                      elapsed_ms=0,success=False,billing_state="reserved")
        db.add(row)
        db.commit()
        return row.id


def finish(engine, call_id, elapsed, success, state, counts=None, cfg=None):
    with Session(engine) as db:
        row = db.get(LLMCall, call_id)
        row.elapsed_ms, row.success, row.billing_state = elapsed, success, state
        if counts is not None:
            row.input_tokens, row.output_tokens = counts[:2]
            row.cost = cost(cfg, *counts[:2])
            if row.model == "deepseek-flash":
                hits = counts[2] if len(counts) > 2 else None
                if hits is not None and 0 <= hits <= row.input_tokens:
                    row.cache_hit, row.cache_miss = hits, row.input_tokens - hits
                row.cost = flash_cost(row.called_at, row.cache_hit or 0,
                                      row.input_tokens - (row.cache_hit or 0), row.output_tokens)
        elif state == "failed":
            row.cost = 0
        db.add(row)
        db.commit()
