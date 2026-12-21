"""The trend engine's channel and Supertrend output, and the adapter that reads it.

Donchian and Supertrend were added because the catalogue carried three strategies
(``trend.donchian``, ``bo.donchian``, ``trend.supertrend``) that named no detector:
the concepts were documented, nothing computed them. These tests hold the published
contract steady: the blocks exist, the breakout is dated where it happened, and the
directional adapter prefers the price-based facts over the smoothed ones.
"""

from __future__ import annotations

from app.engines.analyzers.technical import TrendEngine
from app.engines.config import IndicatorConfig
from app.engines.strategies.detection import EXTRACTORS
from tests.engines.conftest import make_market, synthetic_walk


def _trend(closes: list[float]):
    return TrendEngine().run(make_market(closes))


def test_trend_engine_publishes_donchian_and_supertrend() -> None:
    result = _trend(synthetic_walk(300, drift=0.5, sigma=2.0, seed=11))
    assert result.status == "success"
    for block in ("donchian", "supertrend"):
        assert block in result.results
    assert {"period", "upper", "lower", "middle", "state", "breakout", "series"} <= set(
        result.results["donchian"]
    )
    assert {"period", "multiplier", "value", "side", "flip", "series"} <= set(result.results["supertrend"])


def test_donchian_breakout_is_dated_at_the_bar_that_broke_the_level() -> None:
    # The trend engine needs 78 bars (Ichimoku warmup) before it computes at all.
    closes = [100.0] * 80 + [100.0, 101.0, 104.0, 106.0]
    result = _trend(closes)
    channel = result.results["donchian"]
    assert channel["state"] == "breakout_up"
    breakout = channel["breakout"]
    assert breakout is not None
    assert breakout["side"] == "up"
    # The break is the first close above the prior channel, not the latest bar.
    assert breakout["index"] == len(closes) - 3
    # The level is the channel the bar closed above (synthetic candles carry a
    # 0.01 wick pad, so it is the flat 100.00 tape plus that pad).
    assert float(breakout["level"]) < closes[breakout["index"]]


def test_donchian_inside_channel_reports_no_breakout() -> None:
    result = _trend([100.0] * 100)
    channel = result.results["donchian"]
    assert channel["state"] in {"inside", "at_upper", "at_lower"}
    assert channel["breakout"] is None


def test_supertrend_reports_side_and_last_flip() -> None:
    up_then_down = [100.0 + index for index in range(50)] + [149.0 - index * 2 for index in range(30)]
    result = _trend(up_then_down)
    supertrend = result.results["supertrend"]
    assert supertrend["side"] == "bearish"
    assert supertrend["flip"] is not None
    assert supertrend["flip"]["side"] == "bearish"
    assert int(supertrend["value"]) > 0


def test_trend_engine_minimum_bars_covers_the_new_warmups() -> None:
    config = IndicatorConfig()
    engine_minimum = TrendEngine.minimum_bars(config)
    result = TrendEngine().run(make_market([100.0] * (engine_minimum - 1)))
    assert result.status != "success"
    assert result.error is not None
    assert str(engine_minimum) in str(result.error.message)


def test_adapter_prefers_supertrend_then_channel_then_smoothers() -> None:
    adapter = EXTRACTORS["technical.trend"]
    assert adapter({"supertrend": {"side": "bearish"}, "adx": {"plus_di": 30.0, "minus_di": 10.0}})[0] == "BEARISH"
    assert adapter({"donchian": {"state": "breakout_up"}, "psar": {"side": "above_price"}})[0] == "BULLISH"
    assert adapter({"adx": {"plus_di": 30.0, "minus_di": 10.0}})[0] == "BULLISH"
    assert adapter({"psar": {"side": "above_price"}})[0] == "BEARISH"
    assert adapter({})[0] == "NEUTRAL"


def test_three_catalogue_strategies_now_run_through_the_trend_engine() -> None:
    from app.engines.strategies.catalog import get_strategy

    for strategy_id in ("trend.donchian", "bo.donchian", "trend.supertrend"):
        strategy = get_strategy(strategy_id)
        assert strategy is not None, strategy_id
        assert strategy.detector == "technical.trend"
        assert strategy.status == "IMPLEMENTED"
        assert strategy.executable is True
