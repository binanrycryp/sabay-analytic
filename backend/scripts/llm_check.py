"""Live provider check: reachability, /models and one tiny completion each.

Prints statuses and latencies only — never an API key or a full error body that
could echo one.

    .venv/Scripts/python.exe scripts/llm_check.py [--no-chat]
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SPT_ENV", "dev")

import httpx  # noqa: E402

from app.engines.llm.providers import load_env, provider_order, providers_from_env  # noqa: E402


def scrub(text: str) -> str:
    """Never print anything that could contain a credential."""
    cleaned = text
    for candidate in load_env().values():
        if len(candidate) > 12 and candidate.startswith(("nvapi", "cfut", "sk-", "blaze", "gsk")):
            cleaned = cleaned.replace(candidate, "[redacted]")
    return cleaned[:160].replace("\n", " ")


async def check(provider, *, chat: bool) -> None:
    headers = {"Authorization": f"Bearer {provider.api_key}", "accept": "application/json"}
    started = time.perf_counter()
    try:
        response = await httpx.AsyncClient(timeout=20.0).get(f"{provider.base_url}/models", headers=headers)
        latency = round((time.perf_counter() - started) * 1000, 1)
        count = None
        try:
            payload = response.json()
            models = payload.get("data") if isinstance(payload, dict) else None
            count = len(models) if isinstance(models, list) else None
        except Exception:
            count = None
        print(f"  {provider.id:10s} models: HTTP {response.status_code} · {latency:7.1f} ms · models={count}")
    except httpx.HTTPError as exc:
        print(f"  {provider.id:10s} models: unreachable ({type(exc).__name__})")
        return

    if not chat:
        return
    payload = {
        "model": provider.fast_model,
        "messages": [{"role": "user", "content": "Reply with the single word: OK"}],
        # 8 tokens is enough for a chat model and *not* enough for a reasoning
        # model: gemini-3 spends the whole budget thinking and returns a message
        # with no content at all, which used to read as a provider failure.
        "max_tokens": 300,
        "temperature": 0,
    }
    started = time.perf_counter()
    try:
        response = await httpx.AsyncClient(timeout=40.0).post(
            f"{provider.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {provider.api_key}", "content-type": "application/json"},
            json=payload,
        )
        latency = round((time.perf_counter() - started) * 1000, 1)
        if response.status_code >= 400:
            print(f"  {provider.id:10s} chat  : HTTP {response.status_code} · {scrub(response.text)}")
            return
        data = response.json()
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        text = message.get("content") or message.get("reasoning_content")
        finish = choice.get("finish_reason")
        if not text:
            print(
                f"  {provider.id:10s} chat  : empty content"
                f" (finish={finish}, usage={data.get('usage')})"
            )
            return
        print(
            f"  {provider.id:10s} chat  : OK · {latency:7.1f} ms · {scrub(str(text))!r}"
            f" · finish={finish}"
        )
    except Exception as exc:
        print(f"  {provider.id:10s} chat  : failed ({type(exc).__name__})")


async def main() -> int:
    env = load_env()
    providers = provider_order(providers_from_env(env), env)
    print(f"configured providers: {len(providers)}")
    for provider in providers:
        print(
            f"  - {provider.id:10s} {provider.base_url}  "
            f"reasoning={provider.reasoning_model}  fast={provider.fast_model}"
        )
    print("\nreachability:")
    chat = "--no-chat" not in sys.argv
    for provider in providers:
        await check(provider, chat=chat)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
