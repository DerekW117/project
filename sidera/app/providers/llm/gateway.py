import asyncio
import time

import openai
from openai import AsyncOpenAI
from sqlmodel import Session

from .local import LocalServer
from .storage import CONFIG, MODELS, BudgetExceeded, cloud_key, finish, reserve, value


class ModelFailure(Exception):
    pass


class Gateway:
    def __init__(self, engine):
        self.engine = engine
        self.local = LocalServer()

    async def attempt(self, provider, prompt, task, limit):
        cfg = MODELS[provider]
        try:
            if provider == "qwen":
                url, key = await self.local.endpoint()
            else:
                url, key = cfg["base"], await asyncio.to_thread(cloud_key, self.engine, provider)
        except Exception:
            raise ModelFailure("模型尚未就绪，请检查密钥、钥匙串或本地模型文件") from None
        call_id = reserve(self.engine, task, provider, prompt, limit)
        tick = time.monotonic()
        state, counts, success = "uncertain", None, False
        try:
            async with AsyncOpenAI(base_url=url, api_key=key, max_retries=0, timeout=60) as client:
                options = {"extra_body":{"thinking":{"type":"disabled"}}} if provider == "deepseek" else {}
                if provider=="qwen" and task=="calendar":
                    options["response_format"]={"type":"json_schema","json_schema":{"name":"events",
                        "schema":{"type":"array","items":{"type":"integer"},"maxItems":24}}}
                answer = await client.chat.completions.create(model=cfg["model"], messages=[{"role":"user","content":prompt}],
                                                              max_tokens=limit, **options)
            if answer.usage:
                counts = answer.usage.prompt_tokens, answer.usage.completion_tokens
                state = "estimated"
            content = answer.choices[0].message.content if answer.choices else None
            if not content or not content.strip():
                raise ModelFailure("模型未返回文字")
            success = True
            return {"model":cfg["model"], "provider":provider, "text":content.strip()}
        except openai.APIStatusError as exc:
            if 400 <= exc.status_code < 500 and exc.status_code != 408:
                state = "failed"
            raise ModelFailure(f"模型服务返回 HTTP {exc.status_code}") from None
        except openai.APITimeoutError:
            raise
        except openai.APIError:
            raise ModelFailure("连接模型服务失败") from None
        finally:
            finish(self.engine, call_id, round(1000*(time.monotonic()-tick)), success, state, counts, cfg)

    async def run(self, task, prompt, exact=None, perspective="美股"):
        with Session(self.engine) as db:
            primary = exact or value(db, "task."+task, CONFIG["tasks"].get(task))
        if not exact and task in CONFIG.get("task_guidance", {}):
            guidance_key = "news_score_cn" if task == "news_score" and perspective == "中国市场" else task
            prompt = CONFIG["task_guidance"][guidance_key] + "\n\n" + prompt
        score_prompt = None
        if task == "news_score" and not exact:
            from app.training.scoring import examples
            score_prompt = prompt + ("\n用户的人工标注。按其中体现的偏好打分：与「没用」同类的新闻（同一类地区、行业、公司规模或题材）给 1–2 分，"
                       "与「有用」「应该排更前」同类的给高分，有理由时以理由为准。\n")
        providers = [primary]
        if not exact and primary != CONFIG["fallback"]:
            providers.append(CONFIG["fallback"])
        last = None
        for provider in providers:
            if score_prompt is not None:
                if perspective == "中国市场" and provider != "qwen":
                    prompt = score_prompt + examples(self.engine, perspective, preserve_baseline=True)
                else:
                    prompt = score_prompt + examples(self.engine, perspective)
            for retry in range(2):
                try:
                    result = await self.attempt(provider, prompt, task, 128 if exact else 1024)
                    if provider != primary:
                        result["fallback_reason"] = str(last)
                    return result
                except openai.APITimeoutError:
                    last = ModelFailure("模型请求超时")
                    if retry == 0:
                        continue
                except BudgetExceeded as exc:
                    if task == "news_score":
                        raise
                    last = exc
                except ModelFailure as exc:
                    last = exc
                break
        raise last or ModelFailure("没有可用模型")
