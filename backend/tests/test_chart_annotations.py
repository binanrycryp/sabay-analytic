"""Chart annotation tests: engine-derived geometry plus grounded LLM narration."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services import annotations


def _bars(count: int = 120) -> list[dict[str, Any]]:
    start = datetime(2026, 12, 1, tzinfo=UTC)
    price = 100.0
    bars: list[dict[str, Any]] = []
    for index in range(count):
        # A gentle trend with alternating gaps, enough for FVGs and structure.
        drift = 0.6 if index % 7 else -1.4
        open_ = price
        close = price + drift
        high = max(open_, close) + 0.5
        low = min(open_, close) - 0.5
        bars.append(
            {
                "t": int((start + timedelta(hours=index)).timestamp() * 1000),
                "o": round(open_, 2),
                "h": round(high, 2),
                "l": round(low, 2),
                "c": round(close, 2),
                "v": 100 + index,
            }
        )
        price = close
    return bars


def test_build_returns_drawable_geometry_from_engines():
    payload = annotations.build("TESTUSD", "1h", bars=_bars())

    assert payload["available"] is True
    assert payload["source"].startswith("engines:")
    assert payload["last_price"] > 0
    for zone in payload["zones"]:
        assert zone["low"] <= zone["high"]
        assert zone["from_ms"] is not None
        assert zone["label"]
        assert zone["group"] in {"fvg", "inverse_fvg", "order_block", "breaker", "mitigation"}
    for line in payload["lines"]:
        assert line["price"] > 0


def test_build_reports_unavailable_without_bars():
    payload = annotations.build("TESTUSD", "1h", bars=[])

    assert payload["available"] is False
    assert "no closed bars" in payload["reason"]


def test_ms_parses_iso_and_epoch_and_rejects_junk():
    assert annotations._ms("2026-12-01T00:00:00+00:00") == 1_796_083_200_000
    assert annotations._ms(1_796_083_200) == 1_796_083_200_000
    assert annotations._ms("not a time") is None
    assert annotations._ms(None) is None


def test_clean_drops_instruction_echo():
    raw = (
        "The user wants me to identify which zones matter. I need to be brief.\n"
        "ob-1 is the nearest bullish order block.\n"
        "No preamble, no restating the task.\n"
        "brk-2 is the freshest breaker above price."
    )
    cleaned = annotations._clean(raw)

    assert "user wants" not in cleaned
    assert "I need to be brief" not in cleaned
    assert "preamble" not in cleaned
    assert "ob-1" in cleaned
    assert "brk-2" in cleaned


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text
        self.provider = "fake"
        self.model = "fake-1"


class _FakeRouter:
    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> _FakeResponse:
        self.requests.append(request)
        return _FakeResponse(self.text)


def test_explain_reports_invented_citations_instead_of_showing_them():
    payload = {
        "zones": [
            {"id": "ob-0", "label": "OB", "direction": "bullish", "low": 100.0, "high": 101.0},
            {"id": "fvg-1", "label": "FVG", "direction": "bearish", "low": 105.0, "high": 106.0},
        ],
        "last_price": 102.5,
    }
    router = _FakeRouter("ob-0 is nearest. ob-9 is also important.")

    result = asyncio.run(annotations.explain(payload, router=router))

    assert result["available"] is True
    assert result["cited"] == ["ob-0", "ob-9"]
    assert result["unsupported_citations"] == ["ob-9"]
    assert result["grounded"] is False
    assert "102.5" in router.requests[0].prompt


def test_explain_is_grounded_when_every_citation_exists():
    payload = {
        "zones": [{"id": "ob-0", "label": "OB", "direction": "bullish", "low": 100.0, "high": 101.0}],
        "last_price": 100.5,
    }
    result = asyncio.run(
        annotations.explain(payload, router=_FakeRouter("ob-0 is the zone that matters."))
    )

    assert result["grounded"] is True
    assert result["unsupported_citations"] == []


def test_explain_without_zones_does_not_call_a_model():
    router = _FakeRouter("ob-0")

    result = asyncio.run(annotations.explain({"zones": [], "last_price": 1.0}, router=router))

    assert result["available"] is False
    assert router.requests == []


def test_explain_survives_provider_failure():
    class _Boom:
        async def complete(self, request: Any) -> Any:
            raise RuntimeError("provider down")

    payload = {"zones": [{"id": "ob-0", "label": "OB", "direction": "bullish", "low": 1, "high": 2}]}
    result = asyncio.run(annotations.explain(payload, router=_Boom()))

    assert result["available"] is False
    assert "provider down" in result["reason"]
