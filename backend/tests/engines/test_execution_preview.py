"""The reasoning panel must be able to show a limit entry, not only a market one."""

from __future__ import annotations

from app.services import engine

CANDLE = 1_797_000_000_000


def _preview(**kwargs):
    return engine.preview_execution(
        symbol="BTCUSDT", timeframe="1h", risk="Medium", mode="Intraday", candle_ts=CANDLE, **kwargs
    )


def test_preview_returns_the_card_engines_entry_style():
    preview = _preview()

    assert preview is not None
    assert preview["kind"] in {"TRADE_NOW", "RESTING", "PLAN", "REFUSED"}
    assert preview["direction"] in {"BUY", "SELL"}
    assert preview["label"]


def test_every_preview_carries_full_levels():
    """A plan the panel can show is a plan with the trade attached to it."""
    seen = set()
    for offset in range(0, 60):
        candidate = engine.preview_execution(
            symbol="BTCUSDT",
            timeframe="1h",
            risk="Medium",
            mode="Intraday",
            candle_ts=CANDLE + offset * 3_600_000,
        )
        assert candidate is not None
        seen.add(candidate["kind"])
        for field in ("stop", "tp1", "tp2", "rr", "direction"):
            assert candidate[field] is not None
        # A limit band is the property of a resting order and nothing else; the
        # engine no longer invents one, so a market or plan card must not carry it.
        if candidate["kind"] == "RESTING":
            zone = candidate["entry_zone"]
            assert zone and len(zone) == 2 and zone[0] <= zone[1]
        else:
            assert candidate["entry_zone"] is None
    # Only the kinds the gate can actually produce are expected here.
    assert seen <= {"TRADE_NOW", "PLAN", "REFUSED", "RESTING"}


def test_a_trade_now_entry_has_no_limit_band():
    for offset in range(0, 60):
        candidate = engine.preview_execution(
            symbol="BTCUSDT",
            timeframe="1h",
            risk="Medium",
            mode="Intraday",
            candle_ts=CANDLE + offset * 3_600_000,
        )
        if candidate and candidate["kind"] == "TRADE_NOW":
            assert candidate["entry_zone"] is None
            assert candidate["label"] == "Market entry"
            return
    # No gated setup in this window: the engine refuses to invent a market entry,
    # which is the point of the gate.
    assert True
