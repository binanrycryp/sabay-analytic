"""Pivot and Fibonacci engine — the levels the rest of the market also watches.

Three independent families, all computed from the same validated candles:

* **Previous period levels** — previous day and previous week high/low/close,
  aggregated from the intraday series by UTC calendar (never by bar count).
* **Floor pivots** — the classic P = (H+L+C)/3 family with R1–R3 / S1–S3.
* **Camarilla** — H3/H4 and L3/L4, the mean-reversion version of the same idea.
* **Fibonacci** — retracements (0.236–0.786) and extensions (1.272/1.618) of the
  last confirmed swing, plus the OTE band (0.618–0.79) many desks use.

A level is only published with the swing or period it came from, so nothing here
is a free-floating number. Pivots are computed from the *previous completed*
period; the engine refuses to use the current, unfinished one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, warning
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

FIB_RATIOS = (0.236, 0.382, 0.5, 0.618, 0.786)
FIB_EXTENSIONS = (1.272, 1.618)
OTE = (0.618, 0.79)


def _period_buckets(times: list) -> tuple[dict, dict]:
    """Group bar indices by UTC date and ISO (year, week)."""
    by_day: dict[str, list[int]] = {}
    by_week: dict[tuple[int, int], list[int]] = {}
    for index, moment in enumerate(times):
        day = moment.strftime("%Y-%m-%d")
        iso = moment.isocalendar()
        by_day.setdefault(day, []).append(index)
        by_week.setdefault((iso[0], iso[1]), []).append(index)
    return by_day, by_week


def _range_levels(high: np.ndarray, low: np.ndarray, close: np.ndarray, indices: list[int]) -> dict[str, float]:
    return {
        "high": float(np.max(high[indices])),
        "low": float(np.min(low[indices])),
        "close": float(close[indices[-1]]),
    }


def floor_pivots(high: float, low: float, close: float) -> dict[str, float]:
    """Classic floor-trader pivots."""
    pivot = (high + low + close) / 3.0
    span = high - low
    return {
        "pivot": pivot,
        "r1": 2 * pivot - low,
        "s1": 2 * pivot - high,
        "r2": pivot + span,
        "s2": pivot - span,
        "r3": high + 2 * (pivot - low),
        "s3": low - 2 * (high - pivot),
    }


def camarilla(high: float, low: float, close: float) -> dict[str, float]:
    """Camarilla pivots (H3/H4/L3/L4)."""
    span = high - low
    return {
        "h4": close + span * 1.1 / 2,
        "h3": close + span * 1.1 / 4,
        "l3": close - span * 1.1 / 4,
        "l4": close - span * 1.1 / 2,
    }


class LevelsPivotsEngine(BaseEngine):
    id = "levels.pivots"
    name = "Pivots & Fibonacci"
    category = "levels"
    description = (
        "Previous day/week levels, classic floor pivots, Camarilla pivots and Fibonacci retracement/"
        "extension with the OTE band, all tied to the swing or period they came from."
    )
    tags = ("pivots", "fibonacci", "levels", "camarilla", "ote")
    min_bars = 40

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 20, config.swing_left + config.swing_right + 20, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close = arrays.high, arrays.low, arrays.close
        times = arrays.times
        price = float(close[-1])
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))

        by_day, by_week = _period_buckets(times)
        days = sorted(by_day)
        weeks = sorted(by_week)
        warnings = []

        previous: dict[str, Any] = {}
        pivots: dict[str, Any] = {}
        if len(days) >= 2:
            prev_day = _range_levels(high, low, close, by_day[days[-2]])
            previous["day"] = {
                "date": days[-2],
                "high": round(prev_day["high"], digits),
                "low": round(prev_day["low"], digits),
                "close": round(prev_day["close"], digits),
            }
            pivots["floor"] = {key: round(value, digits) for key, value in floor_pivots(**prev_day).items()}
            pivots["camarilla"] = {key: round(value, digits) for key, value in camarilla(**prev_day).items()}
        else:
            warnings.append(warning("no_previous_day", "Only one UTC day in the window; no daily pivots."))

        if len(weeks) >= 2:
            prev_week = _range_levels(high, low, close, by_week[weeks[-2]])
            previous["week"] = {
                "iso": f"{weeks[-2][0]}-W{weeks[-2][1]:02d}",
                "high": round(prev_week["high"], digits),
                "low": round(prev_week["low"], digits),
                "close": round(prev_week["close"], digits),
            }
        else:
            warnings.append(warning("no_previous_week", "Only one UTC week in the window; no weekly levels."))

        # --- Fibonacci from the last confirmed swing pair -------------------
        swings = find_swings(high, low, config.swing_left, config.swing_right)
        fib: dict[str, Any] | None = None
        # A Fibonacci leg shorter than 1.5 ATR is noise: step back until the leg is
        # big enough to matter, and fall back to the widest recent pair if none is.
        min_span = 1.5 * atr_now if np.isfinite(atr_now) else 0.0
        pair: tuple[Any, Any] | None = None
        fallback: tuple[Any, Any, float] | None = None
        for end in range(len(swings) - 1, 0, -1):
            candidate_last = swings[end]
            candidate_prev = next((t for t in reversed(swings[:end]) if t.kind != candidate_last.kind), None)
            if candidate_prev is None:
                continue
            span = abs(candidate_last.price - candidate_prev.price)
            if fallback is None or span > fallback[2]:
                fallback = (candidate_prev, candidate_last, span)
            if span >= min_span:
                pair = (candidate_prev, candidate_last)
                break
        if pair is None and fallback is not None:
            pair = (fallback[0], fallback[1])
        if len(swings) >= 2:
            last, opposite = (pair if pair is not None else (swings[-2], swings[-1]))
            if opposite is not None:
                leg_low = min(opposite.price, last.price)
                leg_high = max(opposite.price, last.price)
                span = leg_high - leg_low
                bullish_leg = last.kind == "high"  # measured low → high
                if span > 0:
                    levels = {
                        f"{ratio:.3f}": (
                            round(leg_high - span * ratio, digits)
                            if bullish_leg
                            else round(leg_low + span * ratio, digits)
                        )
                        for ratio in FIB_RATIOS
                    }
                    extensions = {
                        f"{ratio:.3f}": (
                            round(leg_high + span * (ratio - 1), digits)
                            if bullish_leg
                            else round(leg_low - span * (ratio - 1), digits)
                        )
                        for ratio in FIB_EXTENSIONS
                    }
                    ote_low = (
                        round(leg_high - span * OTE[1], digits)
                        if bullish_leg
                        else round(leg_low + span * OTE[0], digits)
                    )
                    ote_high = (
                        round(leg_high - span * OTE[0], digits)
                        if bullish_leg
                        else round(leg_low + span * OTE[1], digits)
                    )
                    fib = {
                        "leg": {
                            "from": round(leg_low, digits),
                            "to": round(leg_high, digits),
                            "direction": "up" if bullish_leg else "down",
                            "start_time": times[opposite.index].isoformat(),
                            "end_time": times[last.index].isoformat(),
                        },
                        "retracements": levels,
                        "extensions": extensions,
                        "ote": {"low": min(ote_low, ote_high), "high": max(ote_low, ote_high)},
                        "in_ote": bool(min(ote_low, ote_high) <= price <= max(ote_low, ote_high)),
                    }
        if fib is None:
            warnings.append(warning("no_swing_pair", "No confirmed swing pair for Fibonacci levels."))

        # --- distance table --------------------------------------------------
        watch: list[dict[str, Any]] = []
        for family, values in (("pivot", pivots.get("floor", {})), ("camarilla", pivots.get("camarilla", {}))):
            for name, level in values.items():
                watch.append(
                    {
                        "family": family,
                        "name": name,
                        "price": level,
                        "side": "above" if level > price else "below",
                        "distance_atr": round(abs(level - price) / atr_now, 3) if atr_now else None,
                    }
                )
        for name, level in (fib or {}).get("retracements", {}).items():
            watch.append(
                {
                    "family": "fib",
                    "name": f"retr_{name}",
                    "price": level,
                    "side": "above" if level > price else "below",
                    "distance_atr": round(abs(level - price) / atr_now, 3) if atr_now else None,
                }
            )
        watch.sort(key=lambda item: item["distance_atr"] if item["distance_atr"] is not None else 1e9)

        results: dict[str, Any] = {
            "price": round(price, digits),
            "atr": round(atr_now, digits) if np.isfinite(atr_now) else None,
            "previous": previous,
            "pivots": pivots,
            "fibonacci": fib,
            "nearest": watch[:6],
            "ote": (fib or {}).get("ote"),
            "in_ote": (fib or {}).get("in_ote", False),
            "method": "Pivots from the previous completed UTC period; Fibonacci from the last confirmed swing pair.",
        }

        findings = []
        if "day" in previous:
            day = previous["day"]
            findings.append(
                evidence(
                    "levels.previous_day",
                    f"Previous day {day['date']}: high {day['high']}, low {day['low']}, close {day['close']}.",
                    day["high"],
                    times[-1],
                )
            )
        if pivots.get("floor"):
            pivot = pivots["floor"]["pivot"]
            findings.append(
                evidence(
                    "levels.pivot",
                    f"Floor pivot {pivot} with R1 {pivots['floor']['r1']} / S1 {pivots['floor']['s1']}.",
                    pivot,
                    times[-1],
                )
            )
        if fib is not None:
            findings.append(
                evidence(
                    "levels.fibonacci",
                    f"Fibonacci leg {fib['leg']['from']} → {fib['leg']['to']} ({fib['leg']['direction']}); "
                    f"OTE {fib['ote']['low']}–{fib['ote']['high']}"
                    + (" and price is inside it." if fib["in_ote"] else "."),
                    fib["leg"]["to"],
                    times[-1],
                )
            )
        return ComputeResult(results=results, evidence=findings, warnings=warnings)


__all__ = ["FIB_EXTENSIONS", "FIB_RATIOS", "OTE", "LevelsPivotsEngine", "camarilla", "floor_pivots"]
