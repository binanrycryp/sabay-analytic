"""Honest multi-model voting for LLM decisions.

When ``SPT_LLM_VOTE_PROVIDERS`` names at least two providers and
``SPT_LLM_VOTE_MIN_SAMPLES`` is at least 2, the same decision request is sent to
each named provider independently, every reply is parsed, and a decision is only
accepted when at least ``min_samples`` providers agree on it. Otherwise the caller
keeps the single-model path and records that no voting happened — the desk never
claims an ensemble it did not run.

Every vote is recorded (provider, model, decision, confidence, error) so a published
decision can be traced back to the models that produced it.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from typing import Any

from app.engines.llm.providers import OpenAICompatibleRouter
from app.engines.llm.router import ModelRequest, ModelUnavailableError

#: Decisions that can count as a vote winner, in addition to the priced sides.
VOTE_DECISIONS = {"BUY", "SELL", "BUY_LIMIT", "SELL_LIMIT", "NO_SETUP"}


def parse_json_object(text: str | None) -> dict[str, Any] | None:
    """Extract the first JSON object from a reply, or None. Never raises."""
    if not text:
        return None
    candidate = text.strip()
    if candidate.startswith("```"):
        lines = [line for line in candidate.splitlines() if not line.strip().startswith("```")]
        candidate = "\n".join(lines).strip()
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        pass
    start = candidate.find("{")
    if start < 0:
        return None
    depth = 0
    for index in range(start, len(candidate)):
        char = candidate[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(candidate[start : index + 1])
                    return parsed if isinstance(parsed, dict) else None
                except Exception:
                    return None
    return None


def safe_confidence(value: Any, *, scale_max: float = 1.0, default: float = 0.0) -> float:
    """Parse a model-supplied confidence defensively and clamp it to [0, scale_max].

    Models return numbers, numeric strings, percentages or sometimes prose. A
    non-numeric answer used to raise ``ValueError`` inside the decision path; now it
    becomes ``default`` rather than crashing the read.
    """
    number: float | None = None
    if isinstance(value, bool):
        number = None
    elif isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        cleaned = value.strip().rstrip("%").strip()
        try:
            number = float(cleaned)
        except ValueError:
            number = None
            for token in cleaned.replace(",", " ").split():
                try:
                    number = float(token.rstrip("%"))
                    break
                except ValueError:
                    continue
    if number is None or number != number:  # NaN check
        return default
    if scale_max == 1.0 and number > 1.0:
        # A model answering "72" meant 72%.
        number = number / 100.0
    if scale_max == 100.0 and 0.0 < number <= 1.0:
        number = number * 100.0
    return max(0.0, min(scale_max, number))


async def _ask_provider(
    router: OpenAICompatibleRouter,
    provider_id: str,
    request: ModelRequest,
    timeout: float,
) -> dict[str, Any]:
    providers = [p for p in router.providers if p.id == provider_id]
    if not providers:
        return {"provider": provider_id, "decision": None, "error": "provider not configured"}
    solo = OpenAICompatibleRouter(
        providers,
        response_filter=router.response_filter,
        timeout=min(router.timeout, max(5.0, timeout)),
        # The vote asks for a complete decision schema; reasoning models spend
        # part of the ceiling before the JSON starts, so allow the request's
        # own budget even when the main router's ceiling is lower.
        max_tokens=max(router.max_tokens, int(request.max_tokens or 0)),
        per_provider_concurrency=1,
        retry_attempts=1,
    )
    try:
        response = await asyncio.wait_for(solo.complete(request), timeout=timeout)
    except (TimeoutError, ModelUnavailableError) as exc:
        return {"provider": provider_id, "decision": None, "error": f"{type(exc).__name__}: {exc}"[:160]}
    except Exception as exc:  # pragma: no cover - transport errors
        return {"provider": provider_id, "decision": None, "error": f"{type(exc).__name__}: {exc}"[:160]}
    raw = parse_json_object(response.text)
    if raw is None:
        return {
            "provider": provider_id,
            "model": f"{response.provider}/{response.model}",
            "decision": None,
            "error": "reply contained no JSON object",
        }
    decision = str(raw.get("decision") or "").strip().upper()
    if decision == "NO_TRADE":
        decision = "NO_SETUP"
    return {
        "provider": provider_id,
        "model": f"{response.provider}/{response.model}",
        "decision": decision if decision in VOTE_DECISIONS else None,
        "confidence": safe_confidence(raw.get("confidence"), scale_max=100.0),
        "raw": raw,
        "error": None if decision in VOTE_DECISIONS else f"unknown decision {decision!r}",
    }


async def vote(
    router: OpenAICompatibleRouter,
    request: ModelRequest,
    *,
    provider_ids: list[str],
    min_samples: int,
    timeout: float = 30.0,
) -> dict[str, Any] | None:
    """Ask each named provider and return the winning decision, or None.

    ``None`` means voting was not configured (fewer than two providers or
    ``min_samples < 2``) — the caller must then run the normal single-model path
    and say so in its provenance.
    """
    ids = [pid.strip() for pid in provider_ids if pid.strip()]
    if len(ids) < 2 or min_samples < 2:
        return None
    available = {p.id for p in router.providers}
    ids = [pid for pid in ids if pid in available]
    if len(ids) < 2:
        return None
    votes = await asyncio.gather(*(_ask_provider(router, pid, request, timeout) for pid in ids))
    votes_list = list(votes)
    valid = [row for row in votes_list if row.get("decision")]
    counts = Counter(row["decision"] for row in valid)
    winner: str | None = None
    winner_count = 0
    for decision, count in counts.most_common():
        if count >= min_samples:
            winner, winner_count = decision, count
            break
    winning_row = next((row for row in valid if row.get("decision") == winner), None) if winner else None
    return {
        "mode": "vote",
        "providers": ids,
        "min_samples": min_samples,
        "winner": winner,
        "winner_count": winner_count,
        "agree": bool(winner),
        "raw": winning_row.get("raw") if winning_row else None,
        "votes": [
            {key: row.get(key) for key in ("provider", "model", "decision", "confidence", "error")}
            for row in votes_list
        ],
        "note": (
            "Multi-provider vote: a decision is accepted only when at least "
            f"{min_samples} providers agree."
            if winner
            else (
                f"No decision reached {min_samples} agreeing provider(s); "
                "the desk falls back to single-model/NO_SETUP."
            )
        ),
    }
