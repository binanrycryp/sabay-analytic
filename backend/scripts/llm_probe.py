"""Measure each configured LLM provider with one tiny completion.

Prints provider/model/latency/outcome only. Never prints key material.

Usage:
    .venv/Scripts/python.exe scripts/llm_probe.py ["prompt text"]
"""

from __future__ import annotations

import asyncio
import sys
import time

from app.engines.llm.providers import OpenAICompatibleRouter, providers_from_env
from app.engines.llm.router import ModelRequest


async def main() -> None:
    prompt = sys.argv[1] if len(sys.argv) > 1 else "Reply with exactly: ok"
    providers = providers_from_env()
    if not providers:
        print("no providers configured")
        return
    for provider in providers:
        router = OpenAICompatibleRouter([provider])
        request = ModelRequest(
            role="technical_analyst",
            system="You are terse.",
            prompt=prompt,
            max_tokens=16,
        )
        started = time.perf_counter()
        try:
            response = await router.complete(request)
            elapsed = (time.perf_counter() - started) * 1000
            text = (response.text or "").strip().replace("\n", " ")[:40]
            print(f"{provider.id:<12} {provider.fast_model:<40} {elapsed:7.0f} ms  ok   {text!r}")
        except Exception as exc:
            elapsed = (time.perf_counter() - started) * 1000
            print(f"{provider.id:<12} {provider.fast_model:<40} {elapsed:7.0f} ms  FAIL {type(exc).__name__}: {str(exc)[:80]}")
        finally:
            await router.aclose()


if __name__ == "__main__":
    asyncio.run(main())
