"""Derivatives positioning: measured where published, named as missing elsewhere."""

from __future__ import annotations

import pytest

from app.services import positioning


@pytest.fixture(autouse=True)
def _clear_cache():
    positioning._cache.clear()
    yield
    positioning._cache.clear()


def test_an_instrument_without_a_perpetual_says_so() -> None:
    item = positioning.funding("XAUUSD")
    assert item["available"] is False
    assert "no perpetual contract" in item["reason"]
    assert "funding" in positioning.describe(item)
    assert positioning._cache == {}, "a missing instrument must not be cached as if it answered"


def test_a_reachable_feed_is_measured_not_estimated(monkeypatch) -> None:
    ticker = {
        "result": {
            "mark_price": 47_800.0,
            "index_price": 47_750.0,
            "open_interest": 750_000_000.0,
            "current_funding": -0.0002,
        }
    }
    monkeypatch.setattr(positioning, "_get", lambda url: ticker)
    item = positioning.funding("BTCUSDT")
    assert item["available"] is True
    assert item["funding_rate_pct"] == pytest.approx(-0.02)
    assert item["basis_pct"] == pytest.approx(0.1047, abs=0.001)
    # Deribit reports open interest in USD; it must not be multiplied by price again.
    assert item["open_interest_usd"] == pytest.approx(750_000_000.0)
    assert item["open_interest_contracts"] == pytest.approx(750_000_000 / 47_800.0, abs=0.01)
    line = positioning.describe(item)
    assert "Funding -0.0200% per 8h" in line
    assert "Deribit BTC-PERPETUAL" in line


def test_a_dead_feed_is_reported_not_guessed(monkeypatch) -> None:
    def boom(url: str):
        raise TimeoutError("timed out")

    monkeypatch.setattr(positioning, "_get", boom)
    item = positioning.funding("ETHUSDT")
    assert item["available"] is False
    assert "unreachable" in item["reason"]
    assert "funding_rate_pct" not in item


def test_a_malformed_payload_is_refused(monkeypatch) -> None:
    monkeypatch.setattr(positioning, "_get", lambda url: {"result": {"mark_price": "n/a"}})
    item = positioning.funding("BTCUSDT")
    assert item["available"] is False
    assert "unexpected payload" in item["reason"]


def test_the_answer_is_cached_for_a_few_minutes(monkeypatch) -> None:
    calls: list[str] = []

    def counting(url: str):
        calls.append(url)
        return {
            "result": {
                "mark_price": 47_800.0,
                "index_price": 47_800.0,
                "open_interest": 1.0,
                "current_funding": 0.0,
            }
        }

    monkeypatch.setattr(positioning, "_get", counting)
    positioning.funding("BTCUSDT")
    positioning.funding("BTCUSDT")
    assert len(calls) == 1
    assert positioning.funding("BTCUSDT")["stale"] is False
