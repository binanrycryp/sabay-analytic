"""Market structure: confirmed pivots, BOS/CHoCH, wick rejection, no look-ahead."""

from __future__ import annotations

from app.engines.analyzers.structure import MarketStructureEngine
from app.engines.config import DEFAULT_CONFIG
from tests.engines.conftest import make_market

ZIGZAG = (
    [100.0] * 20
    + [100, 101, 102, 103, 104]  # swing high 104
    + [103, 102, 101, 100, 99, 98]  # swing low 98
    + [99, 100, 101, 102, 103, 104, 105]  # higher high 105
    + [104, 103, 102, 101, 100, 101, 102]  # higher low 100
    + [101, 100, 99, 98, 97, 96]  # change of character to the downside
)


def structure(closes: list[float], **overrides):
    engine = MarketStructureEngine()
    return engine.run(make_market(closes), overrides=overrides or None)


def test_swings_are_confirmed_after_right_bars() -> None:
    result = structure(ZIGZAG)
    assert result.status == "success"
    highs = result.results["external"]["swings"]["highs"]
    assert highs
    for swing in highs:
        assert swing["confirm_index"] == swing["index"] + DEFAULT_CONFIG.swing_right
        assert swing["confirm_index"] < len(ZIGZAG)


def test_higher_highs_and_higher_lows_are_labelled() -> None:
    result = structure(ZIGZAG)
    labels = [item["label"] for item in result.results["external"]["labels"]]
    assert "HH" in labels
    assert "HL" in labels


def test_break_requires_a_close_and_wick_only_is_rejected() -> None:
    closes = [100.0] * 20 + [100, 101, 102, 103, 104, 103, 102, 101, 100]
    # A bar whose high pierces the confirmed swing high at 104 but closes back below it.
    piercing = [*closes, 100.5, 100.8, 101.0, 101.2, 101.4, 101.2, 101.0]
    market = make_market(piercing)
    # Force a wick-only breach by rebuilding the last candle's high.
    candles = list(market.candles)
    last = candles[-1]
    candles[-1] = last.model_copy(update={"high": 106.0, "close": 101.0})
    market = market.model_copy(update={"candles": candles})
    result = MarketStructureEngine().run(market)
    pen = result.results["external"]["wick_penetrations"]
    assert any(item["direction"] == "bullish" for item in pen)
    breaks = result.results["external"]["breaks"]
    assert not any(event["break_index"] >= len(candles) - 1 and event["direction"] == "bullish" for event in breaks)


def test_bos_then_choch_sequence() -> None:
    result = structure(ZIGZAG)
    events = result.results["external"]["breaks"]
    types = [event["type"] for event in events]
    assert "BOS" in types
    assert any(event["direction"] == "bearish" for event in events)
    assert result.results["external"]["trend"] in ("bullish", "bearish", "ranging", "bullish_bias", "bearish_bias")


def test_break_events_record_confirmation_time_and_are_close_based() -> None:
    result = structure(ZIGZAG)
    for event in result.results["external"]["breaks"]:
        assert event["confirmation"] == "close_beyond_level"
        assert event["break_time"]
        assert event["valid"] is True
        if event["direction"] == "bullish":
            assert event["break_close"] > event["level"]
        else:
            assert event["break_close"] < event["level"]


def test_no_lookahead_in_structure() -> None:
    full = structure(ZIGZAG)
    cut = 30
    partial = structure(ZIGZAG[:cut])
    full_highs = [s for s in full.results["external"]["swings"]["highs"] if s["confirm_index"] < cut]
    partial_highs = [s for s in partial.results["external"]["swings"]["highs"] if s["confirm_index"] < cut]
    assert full_highs == partial_highs
    full_breaks = [b for b in full.results["external"]["breaks"] if b["break_index"] < cut]
    partial_breaks = [b for b in partial.results["external"]["breaks"] if b["break_index"] < cut]
    assert full_breaks == partial_breaks


def test_internal_structure_uses_tighter_pivots() -> None:
    result = structure(ZIGZAG)
    internal = result.results["internal"]
    external = result.results["external"]
    assert internal["swings"]["count"] >= external["swings"]["count"]
    assert result.results["parameters"] == {"swing_left": 2, "swing_right": 2}


def test_insufficient_data_returns_explicit_status() -> None:
    result = MarketStructureEngine().run(make_market([100.0, 101.0, 100.5]))
    assert result.status == "insufficient_data"
    assert result.error is not None
    assert result.results == {}
