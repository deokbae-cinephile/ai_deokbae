"""로컬 모델(LM Studio, OpenAI 호환 API) 부르기"""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

from . import config, store

# 이 시간 동안 쓰지 않으면 LM Studio가 모델을 메모리에서 내린다
TTL = 3600
# 로컬 모델이 한국어 답에 섞는 한자·가나
_FOREIGN = re.compile(r"[\u2e80-\u2fdf\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


class LlmError(RuntimeError):
    """사용자에게 그대로 보여도 되는 모델 오류"""


def clean(text: str) -> str:
    return _FOREIGN.sub("", text)


def _body(messages: list[dict], **more: Any) -> dict:
    # 생각하는 과정을 끄면 첫 글자가 빨라진다 (2026-12-25 시험)
    return {
        "model": model(),
        "messages": messages,
        "temperature": 0.3,
        "ttl": TTL,
        "chat_template_kwargs": {"enable_thinking": False},
        **more,
    }


async def stream(messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[dict]:
    """{"text": 조각} 을 내다가 끝에 {"calls": [...]} 를 낸다"""
    calls: dict[int, dict] = {}
    more = {"tools": tools} if tools else {}
    try:
        async with (
            httpx.AsyncClient(timeout=httpx.Timeout(120, connect=3)) as client,
            client.stream(
                "POST", f"{config.LLM_URL}/chat/completions", json=_body(messages, stream=True, max_tokens=900, **more)
            ) as response,
        ):
            if response.status_code != 200:
                detail = (await response.aread()).decode(errors="replace")[:200]
                raise LlmError(f"모델이 답하지 못했어. LM Studio를 확인해 줘. ({response.status_code} {detail})")
            async for line in response.aiter_lines():
                if not line.startswith("data: {"):
                    continue
                choice = (json.loads(line[6:]).get("choices") or [None])[0]
                if not choice:
                    continue
                delta = choice.get("delta") or {}
                if text := clean(delta.get("content") or ""):
                    yield {"text": text}
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(part.get("index", 0), {"id": "", "name": "", "arguments": ""})
                    fn = part.get("function") or {}
                    call["id"] = part.get("id") or call["id"]
                    call["name"] += fn.get("name") or ""
                    call["arguments"] += fn.get("arguments") or ""
    except httpx.ConnectError as e:
        raise LlmError("모델이 꺼져 있어. LM Studio를 켜 줘.") from e
    except (httpx.HTTPError, json.JSONDecodeError) as e:
        raise LlmError("모델의 답이 끊겼어. 다시 말해 줘.") from e
    yield {"calls": list(calls.values())}


async def ask(messages: list[dict], max_tokens: int = 400) -> str:
    """한 번에 받는 짧은 답 (기억 고르기, 브리핑 문장 다듬기)"""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=3)) as client:
            response = await client.post(f"{config.LLM_URL}/chat/completions", json=_body(messages, max_tokens=max_tokens))
            response.raise_for_status()
            return clean(response.json()["choices"][0]["message"].get("content") or "").strip()
    except (httpx.HTTPError, json.JSONDecodeError, KeyError, IndexError) as e:
        raise LlmError("모델이 답하지 못했어.") from e


def model() -> str:
    """답할 모델. 설정에서 고르지 않았으면 기본 모델"""
    return store.settings()["model"] or config.LLM_MODEL


async def models() -> list[str]:
    """LM Studio에서 고를 수 있는 대화 모델"""
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            found = (await client.get(config.LLM_URL.removesuffix("/v1") + "/api/v0/models")).json().get("data", [])
    except httpx.HTTPError, ValueError:
        return []
    return [m["id"] for m in found if m.get("type") in ("llm", "vlm") and "assistant" not in m["id"]]


async def loaded() -> str:
    """ready(바로 답함)·cold(깨워야 함)·off(LM Studio가 꺼짐)"""
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            response = await client.get(config.LLM_URL.removesuffix("/v1") + "/api/v0/models")
            models = response.json().get("data", [])
    except httpx.HTTPError, ValueError:
        return "off"
    return "ready" if any(m.get("id") == model() and m.get("state") == "loaded" for m in models) else "cold"


_waking: asyncio.Task | None = None


def wake() -> None:
    """모델을 미리 올린다. 이미 깨우는 중이면 그대로 둔다"""
    global _waking
    if _waking is None or _waking.done():
        _waking = asyncio.create_task(_wake())


async def _wake() -> None:
    if await loaded() == "cold":
        try:
            await ask([{"role": "user", "content": "안녕"}], max_tokens=1)
        except LlmError:
            pass
