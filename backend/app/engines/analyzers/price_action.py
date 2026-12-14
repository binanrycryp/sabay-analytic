"""Price action engine: explicit, reproducible candle detections.

Every rule below is a numeric condition on the bar itself plus the previous bar
and, where relevant, the ATR. Nothing here is a trading signal.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt
from app.engines.analyzers._swings import atr_at
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

MAX_EVENTS = 40


def _confirmation_time(times: list, index: int) -> str | None:
    """A pattern is only actionable once its bar closes: next bar's open."""
    if index + 1 < len(times):
        return times[index + 1].isoformat()
    return None


def _detection(
    pattern: str,
    direction: str,
    index: int,
    times: list,
    observations: list[str],
    invalidation: str,
    **extra: Any,
) -> dict[str, Any]:
    payload = {
        "pattern": pattern,
        "direction": direction,
        "index": index,
        "time": times[index].isoformat(),
        "confirmation_time": _confirmation_time(times, index),
        "confirmed": index + 1 < len(times),
        "observations": observations,
        "invalidation": invalidation,
    }
    payload.update(extra)
    return payload


class PriceActionEngine(BaseEngine):
    id = "price_action.patterns"
    name = "Price Action Patterns"
    category = "price_action"
    description = (
        "Pin bars, engulfing, inside/outside bars, rejection candles, strong candles, body/wick metrics, "
        "range expansion, breakout, false breakout, retest and momentum shift."
    )
    tags = ("patterns", "candles")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 3, config.breakout_lookback + 2, 10)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        open_price, high, low, close = arrays.open, arrays.high, arrays.low, arrays.close
        times = arrays.times
        size = close.size
        atr_values = atr_at(high, low, close, config.atr_period)

        body = np.abs(close - open_price)
        ranges = np.maximum(high - low, 1e-12)
        upper_wick = high - np.maximum(open_price, close)
        lower_wick = np.minimum(open_price, close) - low
        body_ratio = body / ranges
        bullish = close > open_price
        bearish = close < open_price

        events: list[dict[str, Any]] = []
        start = max(1, size - MAX_EVENTS)

        for index in range(start, size):
            atr_now = float(atr_values[index]) if np.isfinite(atr_values[index]) else None
            candle_range = float(ranges[index])
            candle_body = float(body[index])

            # --- pin bars -------------------------------------------------
            if (
                lower_wick[index] >= config.pin_wick_ratio * max(candle_body, 1e-12)
                and lower_wick[index] >= 0.5 * candle_range
                and body_ratio[index] <= 1.0 - config.strong_body_ratio
                and close[index] >= low[index] + 0.66 * candle_range
            ):
                events.append(
                    _detection(
                        "bullish_pin_bar",
                        "bullish",
                        index,
                        times,
                        [
                            f"lower wick {fmt(float(lower_wick[index]))} is "
                            f"{fmt(float(lower_wick[index] / max(candle_body, 1e-12)), 2)}x the body",
                            f"close sits in the upper third of the range "
                            f"(body ratio {fmt(float(body_ratio[index]), 3)})",
                        ],
                        "Invalidated by a close below the pin bar low.",
                    )
                )
            if (
                upper_wick[index] >= config.pin_wick_ratio * max(candle_body, 1e-12)
                and upper_wick[index] >= 0.5 * candle_range
                and body_ratio[index] <= 1.0 - config.strong_body_ratio
                and close[index] <= high[index] - 0.66 * candle_range
            ):
                events.append(
                    _detection(
                        "bearish_pin_bar",
                        "bearish",
                        index,
                        times,
                        [
                            f"upper wick {fmt(float(upper_wick[index]))} is "
                            f"{fmt(float(upper_wick[index] / max(candle_body, 1e-12)), 2)}x the body",
                            f"close sits in the lower third of the range "
                            f"(body ratio {fmt(float(body_ratio[index]), 3)})",
                        ],
                        "Invalidated by a close above the pin bar high.",
                    )
                )

            # --- engulfing ------------------------------------------------
            if (
                index >= 1
                and bearish[index - 1]
                and bullish[index]
                and open_price[index] <= close[index - 1]
                and close[index] >= open_price[index - 1]
                and body[index] > body[index - 1]
            ):
                events.append(
                    _detection(
                        "bullish_engulfing",
                        "bullish",
                        index,
                        times,
                        [
                            "current bullish body fully covers the previous bearish body",
                            f"body {fmt(candle_body)} > previous body {fmt(float(body[index - 1]))}",
                        ],
                        "Invalidated by a close back below the engulfing candle low.",
                    )
                )
            if (
                index >= 1
                and bullish[index - 1]
                and bearish[index]
                and open_price[index] >= close[index - 1]
                and close[index] <= open_price[index - 1]
                and body[index] > body[index - 1]
            ):
                events.append(
                    _detection(
                        "bearish_engulfing",
                        "bearish",
                        index,
                        times,
                        [
                            "current bearish body fully covers the previous bullish body",
                            f"body {fmt(candle_body)} > previous body {fmt(float(body[index - 1]))}",
                        ],
                        "Invalidated by a close back above the engulfing candle high.",
                    )
                )

            # --- inside / outside ----------------------------------------
            if index >= 1:
                if high[index] <= high[index - 1] and low[index] >= low[index - 1]:
                    events.append(
                        _detection(
                            "inside_bar",
                            "neutral",
                            index,
                            times,
                            ["range is contained inside the previous bar"],
                            "Resolved by a close outside the mother bar.",
                        )
                    )
                if high[index] > high[index - 1] and low[index] < low[index - 1]:
                    events.append(
                        _detection(
                            "outside_bar",
                            "bullish" if close[index] > open_price[index] else "bearish",
                            index,
                            times,
                            ["range engulfs the previous bar on both sides"],
                            "Invalidated by a close back inside the previous range.",
                        )
                    )

            # --- rejection ------------------------------------------------
            if upper_wick[index] >= 0.6 * candle_range and close[index] <= low[index] + 0.35 * candle_range:
                events.append(
                    _detection(
                        "bearish_rejection",
                        "bearish",
                        index,
                        times,
                        ["upper wick is at least 60% of the range", "close returns near the low"],
                        "Invalidated by a close above the rejection wick high.",
                    )
                )
            if lower_wick[index] >= 0.6 * candle_range and close[index] >= high[index] - 0.35 * candle_range:
                events.append(
                    _detection(
                        "bullish_rejection",
                        "bullish",
                        index,
                        times,
                        ["lower wick is at least 60% of the range", "close returns near the high"],
                        "Invalidated by a close below the rejection wick low.",
                    )
                )

            # --- strong candles ------------------------------------------
            if body_ratio[index] >= config.strong_body_ratio and bullish[index]:
                events.append(
                    _detection(
                        "strong_bullish_candle",
                        "bullish",
                        index,
                        times,
                        [f"body is {fmt(float(body_ratio[index]), 3)} of the range (>= {config.strong_body_ratio})"],
                        "Invalidated by a close below the candle open.",
                    )
                )
            if body_ratio[index] >= config.strong_body_ratio and bearish[index]:
                events.append(
                    _detection(
                        "strong_bearish_candle",
                        "bearish",
                        index,
                        times,
                        [f"body is {fmt(float(body_ratio[index]), 3)} of the range (>= {config.strong_body_ratio})"],
                        "Invalidated by a close above the candle open.",
                    )
                )

            # --- range expansion -----------------------------------------
            if atr_now and candle_range >= config.range_expansion_multiple * atr_now:
                events.append(
                    _detection(
                        "range_expansion",
                        "bullish" if bullish[index] else "bearish" if bearish[index] else "neutral",
                        index,
                        times,
                        [f"range {fmt(candle_range)} is {fmt(candle_range / atr_now, 2)}x ATR({config.atr_period})"],
                        "Expansion alone has no invalidation; it describes volatility.",
                    )
                )

            # --- breakout / false breakout --------------------------------
            lookback = config.breakout_lookback
            if index >= lookback:
                prior_high = float(high[index - lookback : index].max())
                prior_low = float(low[index - lookback : index].min())
                buffer_value = (config.false_breakout_atr * atr_now) if atr_now else 0.0
                if close[index] > prior_high:
                    events.append(
                        _detection(
                            "breakout",
                            "bullish",
                            index,
                            times,
                            [f"close {fmt(float(close[index]))} above the {lookback}-bar high {fmt(prior_high)}"],
                            "Invalidated by a close back below the broken level.",
                            level=fmt(prior_high),
                        )
                    )
                elif high[index] > prior_high and close[index] < prior_high - buffer_value:
                    events.append(
                        _detection(
                            "false_breakout",
                            "bearish",
                            index,
                            times,
                            [
                                f"high {fmt(float(high[index]))} traded above {fmt(prior_high)}",
                                f"close {fmt(float(close[index]))} rejected at least {fmt(buffer_value)} back inside",
                            ],
                            "Invalidated by a close above the false-breakout high.",
                            level=fmt(prior_high),
                        )
                    )
                if close[index] < prior_low:
                    events.append(
                        _detection(
                            "breakout",
                            "bearish",
                            index,
                            times,
                            [f"close {fmt(float(close[index]))} below the {lookback}-bar low {fmt(prior_low)}"],
                            "Invalidated by a close back above the broken level.",
                            level=fmt(prior_low),
                        )
                    )
                elif low[index] < prior_low and close[index] > prior_low + buffer_value:
                    events.append(
                        _detection(
                            "false_breakout",
                            "bullish",
                            index,
                            times,
                            [
                                f"low {fmt(float(low[index]))} traded below {fmt(prior_low)}",
                                f"close {fmt(float(close[index]))} reclaimed at least {fmt(buffer_value)}",
                            ],
                            "Invalidated by a close below the false-breakout low.",
                            level=fmt(prior_low),
                        )
                    )

                # --- retest of an earlier breakout -----------------------
                for offset in range(max(lookback, index - config.retest_lookback), index):
                    earlier_high = float(high[offset - lookback : offset].max()) if offset >= lookback else None
                    if earlier_high is not None and close[offset] > earlier_high:
                        if low[index] <= earlier_high <= high[index] and close[index] > earlier_high:
                            events.append(
                                _detection(
                                    "retest",
                                    "bullish",
                                    index,
                                    times,
                                    [f"price returned to the broken level {fmt(earlier_high)} and closed above it"],
                                    "Invalidated by a close below the retested level.",
                                    level=fmt(earlier_high),
                                )
                            )
                        break
                    earlier_low = float(low[offset - lookback : offset].min()) if offset >= lookback else None
                    if earlier_low is not None and close[offset] < earlier_low:
                        if low[index] <= earlier_low <= high[index] and close[index] < earlier_low:
                            events.append(
                                _detection(
                                    "retest",
                                    "bearish",
                                    index,
                                    times,
                                    [f"price returned to the broken level {fmt(earlier_low)} and closed below it"],
                                    "Invalidated by a close above the retested level.",
                                    level=fmt(earlier_low),
                                )
                            )
                        break

        # --- momentum shift ------------------------------------------------
        shift = config.momentum_shift_lookback
        momentum_shift = None
        if size > 2 * shift:
            recent = float(np.sum(close[-shift:] - open_price[-shift:]))
            prior = float(np.sum(close[-2 * shift : -shift] - open_price[-2 * shift : -shift]))
            if prior <= 0 < recent:
                momentum_shift = "bullish_shift"
            elif prior >= 0 > recent:
                momentum_shift = "bearish_shift"
            else:
                momentum_shift = "no_shift"
        else:
            recent = prior = 0.0

        last = size - 1
        candle_math = {
            "index": last,
            "time": times[last].isoformat(),
            "body": fmt(float(body[last])),
            "range": fmt(float(ranges[last])),
            "upper_wick": fmt(float(upper_wick[last])),
            "lower_wick": fmt(float(lower_wick[last])),
            "body_ratio": fmt(float(body_ratio[last]), 4),
            "upper_wick_ratio": fmt(float(upper_wick[last] / ranges[last]), 4),
            "lower_wick_ratio": fmt(float(lower_wick[last] / ranges[last]), 4),
            "direction": "bullish" if bullish[last] else "bearish" if bearish[last] else "flat",
            "range_vs_atr": fmt(
                float(ranges[last] / atr_values[last])
                if np.isfinite(atr_values[last]) and atr_values[last] > 0
                else None,
                3,
            ),
        }

        events.sort(key=lambda event: event["index"])
        events = events[-MAX_EVENTS:]

        items = []
        if events:
            latest = events[-1]
            items.append(
                evidence(
                    "latest_pattern",
                    f"Latest pattern: {latest['pattern']} ({latest['direction']}) at {latest['time']}.",
                    latest["pattern"],
                )
            )
        items.append(
            evidence(
                "latest_candle",
                f"Last candle body is {candle_math['body_ratio']} of its range ({candle_math['direction']}).",
                candle_math["body_ratio"],
            )
        )
        if momentum_shift:
            items.append(
                evidence("momentum_shift", f"Momentum shift over {shift} bars: {momentum_shift}.", momentum_shift)
            )

        results = {
            "events": events,
            "latest_candle": candle_math,
            "momentum_shift": {
                "state": momentum_shift,
                "lookback": shift,
                "recent_body_sum": fmt(recent),
                "prior_body_sum": fmt(prior),
            },
            "parameters": {
                "pin_wick_ratio": config.pin_wick_ratio,
                "strong_body_ratio": config.strong_body_ratio,
                "doji_body_ratio": config.doji_body_ratio,
                "range_expansion_multiple": config.range_expansion_multiple,
                "breakout_lookback": config.breakout_lookback,
                "retest_lookback": config.retest_lookback,
                "false_breakout_atr": config.false_breakout_atr,
            },
        }
        return ComputeResult(results=results, evidence=items)
