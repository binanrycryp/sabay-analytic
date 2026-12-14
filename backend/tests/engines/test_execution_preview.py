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


def test_a_resting_entry_carries_a_limit_band_and_full_levels():
    # Scan candles until the engine arms a limit; the rule is deterministic per
    # candle, so this is a search, not a guess.
    preview = None
    for offset in range(0, 60):
        candidate = engine.preview_execution(
            symbol="BTCUSDT",
            timeframe="1h",
            risk="Medium",
            mode="Intraday",
            candle_ts=CANDLE + offset * 3_600_000,
        )
        if candidate and candidate["kind"] == "RESTING":
            preview = candidate
            break

    assert preview is not None, "no resting entry in 60 consecutive 1h candles"
    zone = preview["entry_zone"]
    assert zone and len(zone) == 2 and zone[0] <= zone[1]
    # A limit is only useful with the trade attached to it.
    for field in ("stop", "tp1", "tp2", "rr"):
        assert preview[field] is not None
    assert preview["direction"] in {"BUY", "SELL"}


def test_a_market_entry_has_no_limit_band():
    preview = None
    for offset in range(0, 60):
        candidate = engine.preview_execution(
            symbol="BTCUSDT",
            timeframe="1h",
            risk="Medium",
            mode="Intraday",
            candle_ts=CANDLE + offset * 3_600_000,
        )
        if candidate and candidate["kind"] == "TRADE_NOW":
            preview = candidate
            break

    assert preview is not None
    assert preview["entry_zone"] is None
