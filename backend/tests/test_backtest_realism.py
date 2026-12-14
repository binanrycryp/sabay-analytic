"""Backtest realism: friction priced in R, chronological split, honest caveats.

A lab that reports gross R on one in-sample window is how a strategy gets called
"profitable" before it has ever paid a spread. These tests pin the parts that make
the number mean something: costs always apply, the split is chronological, a quiet
window still returns a complete shape, and the caveats travel with the result.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services import backtest, market


def bars(count: int = 320, *, step_minutes: int = 15) -> list[dict]:
    """A trending zig-zag that the EMA-pullback ruleset can actually trade."""
    start = datetime(2026, 5, 4, tzinfo=UTC)
    rows: list[dict] = []
    price = 2400.0
    for index in range(count):
        swing = 1.0 if (index // 12) % 2 == 0 else -1.0
        nxt = price + swing
        rows.append(
            {
                "t": int((start + timedelta(minutes=step_minutes * index)).timestamp() * 1000),
                "o": price,
                "h": max(price, nxt) + 0.6,
                "l": min(price, nxt) - 0.6,
                "c": nxt,
                "v": 100.0,
            }
        )
        price = nxt
    return rows


@pytest.fixture()
def feed(monkeypatch):
    series = bars()
    monkeypatch.setattr(market, "candles", lambda *a, **k: series)
    monkeypatch.setattr(
        market,
        "symbol_info",
        lambda symbol: type(
            "Info", (), {"id": symbol, "digits": 2, "pip": 0.1, "base": 2400.0, "session": "24/5", "label": symbol}
        )(),
    )
    return series


def test_the_costs_block_is_always_present(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200)
    assert set(result["costs"]) >= {"spread", "slippage_per_fill", "commission", "priced_into_r"}
    assert result["costs"]["priced_into_r"] is True


def test_a_quiet_window_still_returns_the_full_shape(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=1)
    for key in ("costs", "walk_forward", "by_side", "caveats", "equity", "trades"):
        assert key in result
    assert result["caveats"]


def test_friction_lowers_the_reported_r_when_trades_exist(feed):
    priced = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200, spread=0.0, slippage=0.0)
    costly = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200, spread=2.0, slippage=1.0)
    if priced["trades"] == 0:
        pytest.skip("the fixture produced no trades to price")
    assert costly["total_r"] <= priced["total_r"]
    assert costly["costs"]["friction_r_per_trade"] > 0


def test_walk_forward_splits_chronologically(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200, walk_forward=True)
    split = result["walk_forward"]
    assert split is not None
    assert split["split"] == "chronological halves"
    total = split["in_sample"]["trades"] + split["out_sample"]["trades"]
    assert total <= result["trades"]


def test_walk_forward_is_opt_in(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200)
    assert result["walk_forward"] is None


def test_both_sides_are_reported_even_when_one_never_fires(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200)
    assert set(result["by_side"]) == {"BUY", "SELL"}
    assert "trades" in result["by_side"]["BUY"] or result["by_side"]["BUY"]["trades"] == 0


def test_the_caveats_never_call_a_short_sample_proof(feed):
    result = backtest.run(rules="ema_pullback", symbol="XAUUSD", timeframe="15m", bars=200)
    joined = " ".join(result["caveats"]).lower()
    assert "out-of-sample" in joined
    assert "30 trades" in joined
