"""Moving average indicators: SMA, EMA, WMA, VWMA."""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from app.engines.indicators.numeric import ema, sma, wma


def vwma(close: np.ndarray, volume: np.ndarray, period: int) -> np.ndarray:
    """Volume-weighted moving average.

    ``sum(close * volume) / sum(volume)``. Bars whose window volume sums to zero
    produce NaN rather than a fabricated value.
    """
    close = np.asarray(close, dtype=float)
    volume = np.asarray(volume, dtype=float)
    out = np.full(close.shape, np.nan)
    if period <= 0 or close.size < period:
        return out
    weights = sma(close * volume, period) * period
    totals = sma(volume, period) * period
    valid = np.isfinite(weights) & np.isfinite(totals) & (totals > 0)
    out[valid] = weights[valid] / totals[valid]
    return out


def moving_average_set(
    close: np.ndarray,
    volume: np.ndarray,
    ema_periods: tuple[int, ...],
    sma_periods: tuple[int, ...],
    wma_period: int,
    vwma_period: int,
) -> dict[str, dict[int, np.ndarray]]:
    """Every configured moving average, keyed by family then period."""
    return {
        "ema": {period: ema(close, period) for period in ema_periods},
        "sma": {period: sma(close, period) for period in sma_periods},
        "wma": {wma_period: wma(close, wma_period)},
        "vwma": {vwma_period: vwma(close, volume, vwma_period)},
    }


def describe_stack(close: np.ndarray, averages: dict[str, dict[int, np.ndarray]]) -> dict[str, Any]:
    """Classify price against the EMA stack (deterministic, no forecast)."""
    last = float(close[-1])
    levels: dict[str, float | None] = {}
    for family in ("ema", "sma"):
        for period, series in averages[family].items():
            value = series[-1]
            levels[f"{family}_{period}"] = None if not np.isfinite(value) else float(value)

    ordered = [levels.get(f"ema_{p}") for p in (9, 21, 50, 200)]
    known = [value for value in ordered if value is not None]
    relation = "unknown"
    if ordered[0] is not None and ordered[-1] is not None:
        stack = [value for value in ordered if value is not None]
        if all(a > b for a, b in itertools.pairwise(stack)) and last > stack[0]:
            relation = "bullish_stack"
        elif all(a < b for a, b in itertools.pairwise(stack)) and last < stack[0]:
            relation = "bearish_stack"
        else:
            relation = "mixed"

    above = sum(1 for value in known if last > value)
    return {
        "last_close": last,
        "levels": levels,
        "ema_stack": relation,
        "averages_above_price": above,
        "averages_below_price": len(known) - above,
    }
