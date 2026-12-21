"""Trend indicators: Parabolic SAR and Ichimoku Cloud (no look-ahead)."""

from __future__ import annotations

import numpy as np

from app.engines.indicators.numeric import rolling_max, rolling_min


def psar(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    initial: float,
    step: float,
    maximum: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Parabolic SAR.

    Returns ``(sar, trend)`` where ``trend`` is +1 (up) / -1 (down) per bar.
    Standard acceleration-factor progression: AF starts at ``initial``, grows by
    ``step`` on every new extreme, and never exceeds ``maximum``. The SAR is
    clamped by the previous two bars' lows (uptrend) or highs (downtrend) so the
    stop never sits inside the recent range.
    """
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    size = close.size
    sar = np.full(size, np.nan)
    trend = np.zeros(size, dtype=int)
    if size < 3:
        return sar, trend

    uptrend = close[1] >= close[0]
    trend[1] = 1 if uptrend else -1
    acceleration = initial
    extreme = float(high[1]) if uptrend else float(low[1])
    sar[1] = float(low[0]) if uptrend else float(high[0])

    for index in range(2, size):
        candidate = sar[index - 1] + acceleration * (extreme - sar[index - 1])
        if uptrend:
            candidate = min(candidate, low[index - 1], low[index - 2])
            if low[index] < candidate:
                uptrend = False
                candidate = extreme
                extreme = float(low[index])
                acceleration = initial
            elif high[index] > extreme:
                extreme = float(high[index])
                acceleration = min(acceleration + step, maximum)
        else:
            candidate = max(candidate, high[index - 1], high[index - 2])
            if high[index] > candidate:
                uptrend = True
                candidate = extreme
                extreme = float(high[index])
                acceleration = initial
            elif low[index] < extreme:
                extreme = float(low[index])
                acceleration = min(acceleration + step, maximum)
        sar[index] = candidate
        trend[index] = 1 if uptrend else -1
    return sar, trend


def ichimoku(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    tenkan: int,
    kijun: int,
    senb: int,
    displacement: int,
) -> dict[str, np.ndarray]:
    """Ichimoku Cloud with explicit historical projection.

    Alignment rule: every returned array is indexed by **the bar at which the
    value is plotted**, so a consumer reading index ``i`` only ever sees
    information available at or before ``i``.

    * ``tenkan`` / ``kijun`` are computed at the bar itself.
    * ``senkou_a`` / ``senkou_b`` are the values computed ``displacement`` bars
      earlier (the cloud drawn today was projected from the past).
    * ``chikou_plot`` is the standard Chikou line: ``close`` shifted back by
      ``displacement``. It is a *plot* series — a value at index ``i`` is the
      close of bar ``i + displacement``, so it must never be read as information
      known at ``i``. The engine publishes ``chikou_vs_price`` for that check.
    * ``senkou_a_future`` / ``senkou_b_future`` are the next ``displacement``
      projected values; they are labelled as projection in engine output.
    """
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    size = close.size

    def midpoint(period: int) -> np.ndarray:
        highest = rolling_max(high, period)
        lowest = rolling_min(low, period)
        return (highest + lowest) / 2.0

    tenkan_line = midpoint(tenkan)
    kijun_line = midpoint(kijun)
    span_b_raw = midpoint(senb)
    span_a_raw = np.where(np.isfinite(tenkan_line) & np.isfinite(kijun_line), (tenkan_line + kijun_line) / 2.0, np.nan)

    senkou_a = np.full(size, np.nan)
    senkou_b = np.full(size, np.nan)
    base = np.full(size, np.nan)
    shifted = np.full(size, np.nan)
    if size > displacement:
        senkou_a[displacement:] = span_a_raw[:-displacement]
        senkou_b[displacement:] = span_b_raw[:-displacement]
        base[displacement:] = kijun_line[:-displacement]
        shifted[:-displacement] = close[displacement:]

    # The cloud plotted ``displacement`` bars ahead is the raw span computed now:
    # future bar (size + k) draws span_raw[size + k - displacement].
    start = max(0, size - displacement)
    future_a = span_a_raw[start:size]
    future_b = span_b_raw[start:size]

    return {
        "tenkan": tenkan_line,
        "kijun": kijun_line,
        "senkou_a": senkou_a,
        "senkou_b": senkou_b,
        "base_line_plot": base,
        "chikou_plot": shifted,
        "senkou_a_future": future_a,
        "senkou_b_future": future_b,
    }


def donchian(
    high: np.ndarray,
    low: np.ndarray,
    period: int,
) -> dict[str, np.ndarray]:
    """Donchian channel over the ``period`` bars *before* the current one.

    The channel is deliberately shifted by one bar: a channel that includes the
    current high can never be broken by it, which would make every breakout
    invisible. ``upper[i]`` is therefore the highest high of bars
    ``i - period … i - 1``, and ``middle`` is the midpoint of the two.

    Returns ``{"upper", "lower", "middle"}``; the first ``period`` values are NaN.
    """
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    size = high.shape[0]
    upper = np.full(size, np.nan)
    lower = np.full(size, np.nan)
    if period <= 0 or size <= period:
        return {"upper": upper, "lower": lower, "middle": np.full(size, np.nan)}

    prior_high = np.concatenate(([np.nan], high[:-1]))
    prior_low = np.concatenate(([np.nan], low[:-1]))
    raw_high = rolling_max(prior_high, period)
    raw_low = rolling_min(prior_low, period)
    # rolling_max over the shifted series puts bar i's value at index i, so the
    # first usable bar is `period`.
    upper[period:] = raw_high[period:]
    lower[period:] = raw_low[period:]
    middle = (upper + lower) / 2.0
    return {"upper": upper, "lower": lower, "middle": middle}


def supertrend(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    atr_values: np.ndarray,
    multiplier: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Supertrend line and direction.

    The bands are ``(high + low) / 2 ± multiplier × ATR`` with the standard
    ratcheting rule: the final band may only tighten while price stays on its side,
    and the direction flips when a close crosses the opposite final band.

    Returns ``(line, direction)`` where ``direction`` is +1 (price above the line,
    uptrend) or -1 (downtrend). Warmup bars are NaN / 0.
    """
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    atr_values = np.asarray(atr_values, dtype=float)
    size = high.shape[0]
    line = np.full(size, np.nan)
    direction = np.zeros(size, dtype=int)
    if size == 0:
        return line, direction

    midpoint = (high + low) / 2.0
    basic_upper = midpoint + multiplier * atr_values
    basic_lower = midpoint - multiplier * atr_values

    final_upper = np.full(size, np.nan)
    final_lower = np.full(size, np.nan)
    for index in range(size):
        if not np.isfinite(basic_upper[index]) or not np.isfinite(basic_lower[index]):
            continue
        if index == 0:
            final_upper[index] = basic_upper[index]
            final_lower[index] = basic_lower[index]
            direction[index] = 1 if close[index] >= basic_lower[index] else -1
            line[index] = final_lower[index] if direction[index] > 0 else final_upper[index]
            continue

        previous_upper = final_upper[index - 1]
        previous_lower = final_lower[index - 1]
        if not np.isfinite(previous_upper) or not np.isfinite(previous_lower):
            final_upper[index] = basic_upper[index]
            final_lower[index] = basic_lower[index]
            direction[index] = direction[index - 1] if direction[index - 1] else 1
        else:
            final_upper[index] = (
                basic_upper[index]
                if basic_upper[index] < previous_upper or close[index - 1] > previous_upper
                else previous_upper
            )
            final_lower[index] = (
                basic_lower[index]
                if basic_lower[index] > previous_lower or close[index - 1] < previous_lower
                else previous_lower
            )
            previous_direction = direction[index - 1] or 1
            if previous_direction > 0:
                direction[index] = -1 if close[index] < final_lower[index] else 1
            else:
                direction[index] = 1 if close[index] > final_upper[index] else -1
        line[index] = final_lower[index] if direction[index] > 0 else final_upper[index]
    return line, direction
