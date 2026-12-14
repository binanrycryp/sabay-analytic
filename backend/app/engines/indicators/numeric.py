"""Numerical primitives shared by the indicator library.

Conventions
-----------
* Every series is ``float64``, oldest value first, ``NaN`` during warm-up.
* Recurrence indicators are seeded with a simple average of the first full
  window (documented per indicator), never with an arbitrary first value.
* No function mutates its input.
"""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view


def sma(values: np.ndarray, period: int) -> np.ndarray:
    """Simple moving average; NaN until ``period`` observations exist."""
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    total = np.cumsum(np.insert(values, 0, 0.0))
    out[period - 1 :] = (total[period:] - total[:-period]) / period
    return out


def ema(values: np.ndarray, period: int) -> np.ndarray:
    """Exponential moving average seeded with the SMA of the first window."""
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    alpha = 2.0 / (period + 1.0)
    out[period - 1] = float(np.mean(values[:period]))
    for index in range(period, values.size):
        out[index] = alpha * values[index] + (1.0 - alpha) * out[index - 1]
    return out


def wma(values: np.ndarray, period: int) -> np.ndarray:
    """Weighted moving average, linear weights 1..period (newest gets ``period``)."""
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    weights = np.arange(1, period + 1, dtype=float)
    denominator = weights.sum()
    windows = sliding_window_view(values, period)
    out[period - 1 :] = windows @ weights / denominator
    return out


def rolling_max(values: np.ndarray, period: int) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    out[period - 1 :] = sliding_window_view(values, period).max(axis=1)
    return out


def rolling_min(values: np.ndarray, period: int) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    out[period - 1 :] = sliding_window_view(values, period).min(axis=1)
    return out


def rolling_std(values: np.ndarray, period: int, ddof: int = 0) -> np.ndarray:
    """Rolling standard deviation. Default is the population convention (ddof=0)."""
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    if period <= 0 or values.size < period:
        return out
    windows = sliding_window_view(values, period)
    out[period - 1 :] = windows.std(axis=1, ddof=ddof)
    return out


def rolling_mean_valid(values: np.ndarray, period: int) -> np.ndarray:
    """SMA computed on the contiguous valid tail (used after a NaN warm-up)."""
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    valid = np.flatnonzero(np.isfinite(values))
    if valid.size == 0:
        return out
    start = int(valid[0])
    if not np.isfinite(values[start:]).all():
        # Non-contiguous NaN: fall back to a masked window mean per bar.
        for index in range(start + period - 1, values.size):
            window = values[index - period + 1 : index + 1]
            if np.isfinite(window).all():
                out[index] = float(window.mean())
        return out
    segment = values[start:]
    if segment.size < period:
        return out
    out[start + period - 1 :] = sliding_window_view(segment, period).mean(axis=1)
    return out


def wilder(values: np.ndarray, period: int, start: int = 1) -> np.ndarray:
    """Wilder smoothing.

    The first output is the simple mean of ``values[start:start+period]``; each
    later value is ``(previous * (period - 1) + value) / period``.
    """
    values = np.asarray(values, dtype=float)
    out = np.full(values.shape, np.nan)
    first = start + period - 1
    if period <= 0 or values.size <= first:
        return out
    out[first] = float(np.mean(values[start : first + 1]))
    for index in range(first + 1, values.size):
        out[index] = (out[index - 1] * (period - 1) + values[index]) / period
    return out


def first_valid(values: np.ndarray) -> int | None:
    index = np.flatnonzero(np.isfinite(values))
    return int(index[0]) if index.size else None


def last_valid(values: np.ndarray) -> tuple[int, float] | None:
    values = np.asarray(values, dtype=float)
    finite = np.flatnonzero(np.isfinite(values))
    if finite.size == 0:
        return None
    index = int(finite[-1])
    return index, float(values[index])


def safe_div(numerator: float, denominator: float) -> float | None:
    if denominator is None or denominator == 0:
        return None
    return numerator / denominator


def rolling_sum(values: np.ndarray, period: int) -> np.ndarray:
    return sma(values, period) * period
