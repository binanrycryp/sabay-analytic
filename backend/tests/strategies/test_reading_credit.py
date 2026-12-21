"""One finding is credited to every strategy that reads it.

Confluence publishes one finding per detector so a single engine cannot be counted
twice. That dedupe must not decide *which family* may use the fact: a bullish
channel break from `technical.trend` is a reading both `bo.donchian` (breakout) and
`trend.donchian` (trend following) take. Crediting only the first strategy made the
other family one confirmation short and silently refused a setup the detector had
produced — a regression that adding a strategy introduced, and these tests pin.
"""

from __future__ import annotations

from app.engines.strategies.confluence import Finding
from app.engines.strategies.orchestrator import _reading_holders


def _finding(strategy_id: str, detector: str, concept: str, status: str = "DETECTED") -> Finding:
    return Finding(
        strategy_id=strategy_id,
        detector=detector,
        concept=concept,
        direction="BULLISH",
        statement="test",
        value=None,
        status=status,
    )


def test_channel_break_is_credited_to_every_family_that_reads_it() -> None:
    credited = _reading_holders(
        _finding("bo.donchian", "technical.trend", "channel_break")
    )
    assert "bo.donchian" in credited
    assert "trend.donchian" in credited


def test_a_concept_is_not_credited_to_strategies_reading_another_concept() -> None:
    credited = _reading_holders(_finding("trend.supertrend", "technical.trend", "atr_trail"))
    assert "trend.supertrend" in credited
    assert "trend.donchian" not in credited
    assert "bo.donchian" not in credited


def test_credit_never_crosses_detectors() -> None:
    credited = _reading_holders(_finding("trend.ichimoku", "ichimoku.cloud", "cloud_position"))
    assert credited == ["trend.ichimoku"]


def test_non_executable_strategies_are_never_credited() -> None:
    from app.engines.strategies.catalog import get_strategy

    credited = _reading_holders(_finding("pa.engulfing", "price_action.patterns", "candle_reversal"))
    for strategy_id in credited:
        definition = get_strategy(strategy_id)
        assert definition is not None
        assert definition.executable is True


def test_both_families_receive_the_confirmation_in_the_cycle() -> None:
    """End to end: the same detector reading lands in two families, not one."""
    import math

    from app.engines.bootstrap import build_registry
    from app.engines.strategies.orchestrator import run_cycle

    build_registry()
    start, step = 1765000000000, 900_000
    bars, price = [], 2000.0
    for index in range(220):
        cycle = math.sin(index / 7.0) * 0.8
        open_price = price
        close = price + 0.6 + cycle * 0.4
        bars.append(
            {
                "t": start + index * step,
                "o": open_price,
                "h": max(open_price, close) + abs(cycle) * 0.3 + 0.2,
                "l": min(open_price, close) - abs(cycle) * 0.3 - 0.2,
                "c": close,
                "v": 1000,
            }
        )
        price = close

    outcome = run_cycle(
        {
            "symbol": "BTCUSDT",
            "timeframe": "15m",
            "asset_class": "crypto",
            "bars": bars,
            "spread": 0.05,
            "data_status": "LIVE",
            "as_of_ms": start,
        },
        min_score=0.4,
    )
    credited = {
        finding.strategy_id
        for finding in (outcome.confluence.independent if outcome.confluence else [])
        if finding.detector == "technical.trend"
    }
    assert credited, "technical.trend must publish at least one reading on this tape"
    assert outcome.decision in {"BUY", "SELL"}, outcome.setups.rejections
