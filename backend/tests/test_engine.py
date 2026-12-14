"""Engine and market tests — determinism is the contract."""

from __future__ import annotations

from app.services import engine, market


def test_same_inputs_same_card():
    args = dict(
        symbol="XAUUSD", timeframe="15m", playbook="Auto", risk="Medium", mode="Intraday", candle_ts=1_700_000_000_000
    )
    a = engine.analyze(**args)
    b = engine.analyze(**args)
    assert a.as_dict() == b.as_dict()


def test_different_candles_differ():
    base = dict(symbol="XAUUSD", timeframe="15m", playbook="Auto", risk="Medium", mode="Intraday")
    a = engine.analyze(candle_ts=1_700_000_000_000, **base)
    b = engine.analyze(candle_ts=1_700_000_900_000, **base)
    assert a.entry != b.entry or a.direction != b.direction


def test_levels_are_internally_consistent():
    for candle in range(5):
        card = engine.analyze(
            symbol="XAUUSD",
            timeframe="15m",
            playbook="Auto",
            risk="Medium",
            mode="Intraday",
            candle_ts=1_700_000_000_000 + candle * 900_000,
        )
        if card.direction == "BUY":
            assert card.stop < card.entry < card.tp1 < card.tp2
        else:
            assert card.tp2 < card.tp1 < card.entry < card.stop
        assert card.factors_met <= card.factors_total
        # a refused card is refused for one reason only
        assert (card.kind == "REFUSED") == card.refused


def test_rr_floor_refuses():
    refused = 0
    for candle in range(40):
        card = engine.analyze(
            symbol="XAUUSD",
            timeframe="15m",
            playbook="Auto",
            risk="High",
            mode="Scalping",
            candle_ts=1_700_000_000_000 + candle * 900_000,
            min_rr=1.9,
        )
        if card.refused:
            refused += 1
            assert card.kind == "REFUSED"
            assert card.refusal_reason and card.refusal_reason.startswith("reward_risk_below_floor")
    assert refused > 0, "a high R:R floor must refuse at least some cards"


def test_quote_is_stable_and_moves():
    a = market.quote("XAUUSD", 1_700_000_000_000)
    b = market.quote("XAUUSD", 1_700_000_000_000)
    c = market.quote("XAUUSD", 1_700_003_600_000)
    assert a == b
    assert a != c
    assert 3000 < a < 6000


def test_candles_are_coherent():
    bars = market.candles("XAUUSD", "15m", 40, end_ts=1_700_000_000_000)
    assert len(bars) == 40
    for bar in bars:
        assert bar["l"] <= min(bar["o"], bar["c"]) <= max(bar["o"], bar["c"]) <= bar["h"]


def test_factors_breakdown_shape():
    factors = engine.factors_breakdown("XAUUSD", "15m", 1_700_000_000_000)
    assert len(factors) == 6
    assert all(isinstance(f["met"], bool) for f in factors)


def test_stop_sits_inside_the_desk_band():
    """Gold and FX never carry a stop wider than the 100-150 pip band."""
    for symbol, timeframe in (
        ("XAUUSD", "15m"),
        ("XAUUSD", "1h"),
        ("EURUSD", "15m"),
        ("GBPUSD", "4h"),
        ("BTCUSDT", "1h"),
        ("NAS100", "15m"),
    ):
        for step in range(6):
            card = engine.analyze(
                symbol=symbol,
                timeframe=timeframe,
                playbook="Auto",
                risk="High",
                mode="Swing",
                candle_ts=1_700_000_000_000 + step * 3_600_000,
            )
            distance = abs(card.entry - card.stop)
            low, high = engine.stop_band(symbol, card.entry)
            assert low * 0.99 <= distance <= high * 1.01, (symbol, timeframe, distance, low, high)


def test_gold_stop_is_ten_to_fifteen_dollars():
    for step in range(8):
        card = engine.analyze(
            symbol="XAUUSD",
            timeframe="15m",
            playbook="Auto (AI picks best)",
            risk="Medium",
            mode="Intraday",
            candle_ts=1_700_000_000_000 + step * 900_000,
        )
        assert 10.0 <= abs(card.entry - card.stop) <= 15.0
        # targets scale with the stop, so the reward:risk still clears the floor
        assert card.rr >= 1.35


def test_a_close_structure_level_places_the_stop():
    """Support just under price becomes the stop; a far level is ignored."""
    candle = 1_700_000_000_000
    ctx = engine._series("XAUUSD", "15m", candle)
    probe = engine.analyze(
        symbol="XAUUSD", timeframe="15m", playbook="Auto", risk="Medium", mode="Intraday", candle_ts=candle
    )
    atr = ctx["atr"]
    gap = atr * 0.7  # keeps the level inside the desk band
    level = probe.entry - gap if probe.direction == "BUY" else probe.entry + gap
    card = engine.analyze(
        symbol="XAUUSD",
        timeframe="15m",
        playbook="Auto",
        risk="Medium",
        mode="Intraday",
        candle_ts=candle,
        structure_stop=level,
        structure_note="the support from the screenshot",
    )
    distance = abs(card.entry - card.stop)
    assert abs(distance - (gap + atr * 0.15)) < 0.8
    assert 10.0 <= distance <= 15.0
    assert any("Stop placed beyond" in caution for caution in card.cautions)

    far = engine.analyze(
        symbol="XAUUSD",
        timeframe="15m",
        playbook="Auto",
        risk="Medium",
        mode="Intraday",
        candle_ts=candle,
        structure_stop=probe.entry - atr * 9 if probe.direction == "BUY" else probe.entry + atr * 9,
        structure_note="a level far away",
    )
    assert not any("Stop placed beyond" in caution for caution in far.cautions)
    assert 10.0 <= abs(far.entry - far.stop) <= 15.0


def test_a_card_says_where_its_bars_came_from() -> None:
    """A card computed from a screenshot must never call those bars a live feed."""
    from app.services import engine, market

    bars = [dict(bar) for bar in market.candles("XAUUSD", "15m", 80)[-60:]]
    card = engine.analyze(
        symbol="XAUUSD",
        timeframe="15m",
        playbook="Auto (AI picks best)",
        risk="Medium",
        mode="Intraday",
        candle_ts=int(bars[-1]["t"]),
        bars=bars,
        bars_source="image",
    )
    assert card.reasoning.startswith("Gold 15m:")
    assert "Screenshot bars" in card.reasoning
    assert "Live feed" not in card.reasoning

    feed_card = engine.analyze(
        symbol="XAUUSD",
        timeframe="15m",
        playbook="Auto (AI picks best)",
        risk="Medium",
        mode="Intraday",
        candle_ts=int(bars[-1]["t"]),
    )
    assert "Screenshot" not in feed_card.reasoning
