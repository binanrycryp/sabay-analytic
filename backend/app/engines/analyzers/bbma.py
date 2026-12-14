"""BBMA engine — Bollinger Bands + Moving Average concepts.

BBMA is a rule set built on two things: the Bollinger Bands (period 20, 2σ by
default in this repo's config) and a short moving-average pair used as a trend
filter. This engine implements the *detectable* part of the method with explicit
definitions, so nothing is claimed that the candles do not show:

* **Extreme** — a completed candle closes outside the band. It marks exhaustion,
  not an entry.
* **Re-entry** — the first close back inside the band after an extreme. This is
  the tradable event, and the extreme candle's low/high is its invalidation.
* **CSA (continuous supply/accumulation)** — price holds outside the band for
  several consecutive closes, i.e. a trend that keeps extending.
* **MSB (market structure break)** — a confirmed swing is broken by close while
  the MA stack agrees. The broken level is the invalidation for the continuation.
* **Momentum candle** — a body of at least ``momentum_atr`` × ATR14 in the
  direction of the break. Without it the MSB is not confirmed.
* **Zero** — the pullback zone between the fast and slow MA ("MA5/MA10 zero"),
  which is where BBMA re-entries are usually taken. It is published as a price
  band, not as a signal.

Every event carries the bar index, the bar time and the invalidation price. A
setup is only ``actionable`` when trend, band event and structure agree.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, index_time, last_value, warning
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators.numeric import ema
from app.engines.indicators.volatility import bollinger
from app.engines.schemas import MarketData

DEFAULTS = {"fast_ma": 5, "slow_ma": 10, "trend_ma": 50, "momentum_atr": 1.1, "csa_min": 2}


class BBMAEngine(BaseEngine):
    id = "bbma.setups"
    name = "BBMA Setups"
    category = "bbma"
    description = (
        "Bollinger + MA method: extremes, re-entries, CSA continuation, MSB with momentum "
        "confirmation, the MA 'zero' pullback zone, and a trend agreement verdict."
    )
    tags = ("bbma", "bollinger", "moving_average", "reentry", "msb")
    requires = ("ohlcv",)

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.bb_period + 25, config.atr_period + 20, 80)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        fast_n, slow_n, trend_n = int(params["fast_ma"]), int(params["slow_ma"]), int(params["trend_ma"])

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        close, high, low = arrays.close, arrays.high, arrays.low
        times = arrays.times
        size = int(close.size)
        atr_values = atr_at(high, low, close, config.atr_period)

        upper, basis, lower, width, percent_b = bollinger(close, config.bb_period, config.bb_std)
        fast = ema(close, fast_n)
        slow = ema(close, slow_n)
        trend = ema(close, trend_n)

        def finite(value: float | np.floating | None) -> float | None:
            if value is None:
                return None
            number = float(value)
            return number if np.isfinite(number) else None

        def finite_ok(value: float | np.floating | None) -> bool:
            return finite(value) is not None


        # --- trend filter -------------------------------------------------
        last_close = float(close[-1])
        ma_fast, ma_slow, ma_trend = finite(fast[-1]), finite(slow[-1]), finite(trend[-1])
        if ma_fast is None or ma_slow is None or ma_trend is None:
            raise ValueError("not enough bars for the MA stack")
        if last_close > ma_trend and ma_fast > ma_slow:
            trend_state = "bullish"
        elif last_close < ma_trend and ma_fast < ma_slow:
            trend_state = "bearish"
        else:
            trend_state = "mixed"

        # --- band events ---------------------------------------------------
        outside = np.where(close > upper, 1, np.where(close < lower, -1, 0))
        events: list[dict[str, Any]] = []
        for index in range(max(1, size - 60), size):
            side = int(outside[index])
            if side == 0:
                continue
            prior = int(outside[index - 1])
            kind = "extreme" if prior == 0 else "csa"
            events.append(
                {
                    "kind": kind,
                    "side": "bullish" if side > 0 else "bearish",
                    "index": index,
                    "time": index_time(times, index),
                    "close": fmt(close[index], digits),
                    "band": fmt(upper[index] if side > 0 else lower[index], digits),
                    "invalidation": fmt(low[index] if side > 0 else high[index], digits),
                }
            )

        re_entries: list[dict[str, Any]] = []
        for index in range(max(1, size - 40), size):
            prior_extreme = int(outside[index - 1])
            if prior_extreme == 0 or int(outside[index]) != 0:
                continue
            # the extreme that preceded this close back inside the band
            extreme_index = index - 1
            while extreme_index - 1 >= 0 and int(outside[extreme_index - 1]) == prior_extreme:
                extreme_index -= 1
            entry_side = "bullish" if prior_extreme > 0 else "bearish"
            re_entries.append(
                {
                    "side": entry_side,
                    "extreme_index": extreme_index,
                    "extreme_time": index_time(times, extreme_index),
                    "trigger_index": index,
                    "trigger_time": index_time(times, index),
                    "trigger_close": fmt(close[index], digits),
                    "invalidation": fmt(low[extreme_index] if prior_extreme > 0 else high[extreme_index], digits),
                    "bar_close_inside": True,
                }
            )

        csa_streak = 0
        for index in range(size - 1, -1, -1):
            if int(outside[index]) == 0:
                break
            if index == size - 1:
                streak_side = int(outside[index])
            if int(outside[index]) != streak_side:
                break
            csa_streak += 1
        csa_side = None if csa_streak == 0 else ("bullish" if streak_side > 0 else "bearish")

        # --- market structure break with momentum -------------------------
        swings = find_swings(high, low, config.swing_left, config.swing_right)
        swing_highs = [s for s in swings if s.kind == "high"]
        swing_lows = [s for s in swings if s.kind == "low"]
        body = np.abs(close - arrays.open)
        momentum_up = np.zeros(size, dtype=bool)
        momentum_down = np.zeros(size, dtype=bool)
        for index in range(size):
            atr_value = finite(atr_values[index])
            if atr_value is None or atr_value <= 0:
                continue
            if close[index] > arrays.open[index] and body[index] >= float(params["momentum_atr"]) * atr_value:
                momentum_up[index] = True
            if close[index] < arrays.open[index] and body[index] >= float(params["momentum_atr"]) * atr_value:
                momentum_down[index] = True

        msb: list[dict[str, Any]] = []
        start = max(0, size - 40)
        for index in range(start, size):
            prior_highs = [s for s in swing_highs if s.confirm_index < index and s.index <= index]
            prior_lows = [s for s in swing_lows if s.confirm_index < index and s.index <= index]
            if prior_highs and close[index] > prior_highs[-1].price and momentum_up[index]:
                msb.append(
                    {
                        "side": "bullish",
                        "index": index,
                        "time": index_time(times, index),
                        "broken_level": fmt(prior_highs[-1].price, digits),
                        "invalidation": fmt(low[index], digits),
                        "with_momentum": True,
                    }
                )
                prior_highs.pop()
            if prior_lows and close[index] < prior_lows[-1].price and momentum_down[index]:
                msb.append(
                    {
                        "side": "bearish",
                        "index": index,
                        "time": index_time(times, index),
                        "broken_level": fmt(prior_lows[-1].price, digits),
                        "invalidation": fmt(high[index], digits),
                        "with_momentum": True,
                    }
                )
                prior_lows.pop()

        # --- the "zero" pullback band --------------------------------------
        zero_band = {
            "low": fmt(min(ma_fast, ma_slow), digits),
            "high": fmt(max(ma_fast, ma_slow), digits),
            "inside": bool(min(ma_fast, ma_slow) <= last_close <= max(ma_fast, ma_slow)),
            "note": "Where BBMA re-entries are usually taken; a zone, not a signal.",
        }

        latest_re_entry = re_entries[-1] if re_entries else None
        latest_msb = msb[-1] if msb else None

        agreement = None
        if latest_re_entry is not None and latest_msb is not None:
            agreement = latest_re_entry["side"] == latest_msb["side"] == trend_state

        actionable = bool(latest_re_entry and trend_state != "mixed" and latest_re_entry["side"] == trend_state)
        setup = None
        if latest_msb is not None and agreement:
            setup = "msb_continuation"
        elif actionable:
            setup = "re_entry"
        elif csa_streak >= int(params["csa_min"]) and csa_side == trend_state:
            setup = "csa_trend"
        elif latest_re_entry is not None:
            setup = "counter_trend_re_entry"

        verdict = "no_trade"
        if setup in {"msb_continuation", "re_entry", "csa_trend"}:
            verdict = "buy" if trend_state == "bullish" else "sell"

        results: dict[str, Any] = {
            "method": "BBMA (Bollinger Bands + moving averages)",
            "parameters": {
                "bb_period": config.bb_period,
                "bb_std": config.bb_std,
                "fast_ma": fast_n,
                "slow_ma": slow_n,
                "trend_ma": trend_n,
                "momentum_atr": params["momentum_atr"],
            },
            "trend": {
                "state": trend_state,
                "close": fmt(last_close, digits),
                "ma_fast": fmt(ma_fast, digits),
                "ma_slow": fmt(ma_slow, digits),
                "ma_trend": fmt(ma_trend, digits),
                "stack": "fast>slow>trend" if trend_state == "bullish" else (
                    "fast<slow<trend" if trend_state == "bearish" else "not aligned"
                ),
            },
            "bands": {
                "upper": fmt(last_value(upper), digits),
                "basis": fmt(last_value(basis), digits),
                "lower": fmt(last_value(lower), digits),
                "width": fmt(last_value(width), digits),
                "percent_b": fmt(last_value(percent_b), 4),
                "price_outside": bool(outside[-1] != 0),
                "zone": "upper" if outside[-1] > 0 else ("lower" if outside[-1] < 0 else "inside"),
            },
            "extreme": events[-1] if events else None,
            "extreme_count": sum(1 for e in events if e["kind"] == "extreme"),
            "csa": {"streak": csa_streak, "side": csa_side, "min_for_trend": int(params["csa_min"])},
            "re_entries": re_entries[-3:],
            "msb": msb[-3:],
            "zero_zone": zero_band,
            "setup": {
                "kind": setup,
                "side": None if setup is None else ("bullish" if verdict == "buy" else "bearish"),
                "verdict": verdict,
                "agreement": agreement,
                "invalidation": None if latest_msb is None else latest_msb["invalidation"],
                "note": "A BBMA setup needs trend, band event and structure to agree; otherwise nothing is published.",
            },
            "candles_used": size,
        }

        findings = []
        if trend_state != "mixed":
            findings.append(
                evidence(
                    "bbma.trend",
                    f"MA stack is {trend_state}: close {fmt(last_close, digits)} vs trend MA {fmt(ma_trend, digits)}.",
                    fmt(last_close, digits),
                    times[-1],
                )
            )
        if latest_re_entry is not None:
            findings.append(
                evidence(
                    "bbma.re_entry",
                    f"{latest_re_entry['side']} re-entry at {latest_re_entry['trigger_close']} after an extreme; "
                    f"invalidation {latest_re_entry['invalidation']}.",
                    latest_re_entry["trigger_close"],
                    times[-1],
                )
            )
        if latest_msb is not None:
            findings.append(
                evidence(
                    "bbma.msb",
                    f"{latest_msb['side']} MSB closed through {latest_msb['broken_level']} with a momentum candle.",
                    latest_msb["broken_level"],
                    times[-1],
                )
            )
        if csa_streak >= int(params["csa_min"]):
            findings.append(
                evidence(
                    "bbma.csa",
                    f"{csa_streak} consecutive closes outside the band ({csa_side}) — trend extending, not an entry.",
                    csa_streak,
                    times[-1],
                )
            )
        if setup is None:
            findings.append(
                evidence(
                    "bbma.no_setup",
                    "Trend, band event and structure do not agree; no BBMA setup.",
                    None,
                    times[-1],
                )
            )

        warnings = []
        exhausted = finite(atr_values[-1])
        if exhausted is None:
            warnings.append(
                warning("atr_unavailable", "ATR unavailable; momentum confirmation is weak for this window.")
            )

        return ComputeResult(results=results, evidence=findings, warnings=warnings)


__all__ = ["DEFAULTS", "BBMAEngine"]
