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
