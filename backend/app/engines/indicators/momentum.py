"""Momentum indicators: RSI, MACD, Stochastic, CCI, Williams %R, ROC, Momentum."""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from app.engines.indicators.numeric import (
    ema,
    rolling_max,
    rolling_mean_valid,
    rolling_min,
    wilder,
)


def rsi(close: np.ndarray, period: int) -> np.ndarray:
    """Wilder RSI.

    Edge cases are explicit: a flat window (no gains and no losses) yields 50,
    an all-gain window yields 100, an all-loss window yields 0.
    """
    close = np.asarray(close, dtype=float)
    out = np.full(close.shape, np.nan)
    if period <= 0 or close.size <= period:
        return out
    delta = np.diff(close)
    gains = np.where(delta > 0, delta, 0.0)
    losses = np.where(delta < 0, -delta, 0.0)
    avg_gain = np.full(close.shape, np.nan)
    avg_loss = np.full(close.shape, np.nan)
    avg_gain[period] = float(np.mean(gains[:period]))
    avg_loss[period] = float(np.mean(losses[:period]))
    for index in range(period + 1, close.size):
        avg_gain[index] = (avg_gain[index - 1] * (period - 1) + gains[index - 1]) / period
        avg_loss[index] = (avg_loss[index - 1] * (period - 1) + losses[index - 1]) / period

    for index in range(period, close.size):
        gain = avg_gain[index]
        loss = avg_loss[index]
        if loss == 0 and gain == 0:
            out[index] = 50.0
        elif loss == 0:
            out[index] = 100.0
        elif gain == 0:
            out[index] = 0.0
        else:
            rs = gain / loss
            out[index] = 100.0 - 100.0 / (1.0 + rs)
    return out


def macd(close: np.ndarray, fast: int, slow: int, signal: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """MACD line, signal line and histogram (line - signal)."""
    fast_ema = ema(close, fast)
    slow_ema = ema(close, slow)
    line = fast_ema - slow_ema
    valid = np.isfinite(line)
    out_signal = np.full(line.shape, np.nan)
    if valid.any():
        start = int(np.flatnonzero(valid)[0])
        segment = line[start:]
        if segment.size >= signal:
            segment_signal = ema(segment, signal)
            out_signal[start:] = segment_signal
    histogram = line - out_signal
    return line, out_signal, histogram


def stochastic(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, k_period: int, k_smooth: int, d_period: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Raw %K, smoothed %K and %D. Flat windows produce NaN, never 50 by fiat."""
    highest = rolling_max(high, k_period)
    lowest = rolling_min(low, k_period)
    span = highest - lowest
    raw = np.full(close.shape, np.nan)
    valid = span > 0
    raw[valid] = 100.0 * (close[valid] - lowest[valid]) / span[valid]
    smoothed = rolling_mean_valid(raw, k_smooth)
    percent_d = rolling_mean_valid(smoothed, d_period)
    return raw, smoothed, percent_d


def cci(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    """Commodity Channel Index on the typical price with mean deviation."""
    typical = (high + low + close) / 3.0
    out = np.full(close.shape, np.nan)
    if typical.size < period:
        return out
    windows = sliding_window_view(typical, period)
    means = windows.mean(axis=1)
    deviations = np.abs(windows - means[:, None]).mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        values = (typical[period - 1 :] - means) / (0.015 * deviations)
    values = np.where(deviations == 0, np.nan, values)
    out[period - 1 :] = values
    return out


def williams_r(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    highest = rolling_max(high, period)
    lowest = rolling_min(low, period)
    span = highest - lowest
    out = np.full(close.shape, np.nan)
    valid = span > 0
    out[valid] = -100.0 * (highest[valid] - close[valid]) / span[valid]
    return out


def roc(close: np.ndarray, period: int) -> np.ndarray:
    """Percentage rate of change over ``period`` bars."""
    close = np.asarray(close, dtype=float)
    out = np.full(close.shape, np.nan)
    if close.size <= period:
        return out
    with np.errstate(divide="ignore", invalid="ignore"):
        values = 100.0 * (close[period:] / close[:-period] - 1.0)
    out[period:] = np.where(close[:-period] > 0, values, np.nan)
    return out


def momentum(close: np.ndarray, period: int) -> np.ndarray:
    """Absolute momentum: ``close - close[period]``."""
    close = np.asarray(close, dtype=float)
    out = np.full(close.shape, np.nan)
    if close.size <= period:
        return out
    out[period:] = close[period:] - close[:-period]
    return out


def rsi_state(value: float | None, overbought: float, oversold: float, midpoint: float) -> str:
    if value is None:
        return "unavailable"
    if value >= overbought:
        return "overbought"
    if value <= oversold:
        return "oversold"
    return "bullish_bias" if value >= midpoint else "bearish_bias"


def adx_from(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> dict[str, np.ndarray]:
    """ADX with +DI/-DI, used by the trend engine and the regime classifier."""
    from app.engines.indicators.volatility import true_range

    size = close.size
    tr = true_range(high, low, close)
    atr = wilder(tr, period, start=1)

    up = np.zeros(size)
    down = np.zeros(size)
    up[1:] = high[1:] - high[:-1]
    down[1:] = low[:-1] - low[1:]
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_smoothed = wilder(plus_dm, period, start=1)
    minus_smoothed = wilder(minus_dm, period, start=1)

    with np.errstate(divide="ignore", invalid="ignore"):
        plus_di = np.where(atr > 0, 100.0 * plus_smoothed / atr, np.nan)
        minus_di = np.where(atr > 0, 100.0 * minus_smoothed / atr, np.nan)
        total = plus_di + minus_di
        dx = np.where(total > 0, 100.0 * np.abs(plus_di - minus_di) / total, np.nan)

    adx = np.full(size, np.nan)
    first_dx = np.flatnonzero(np.isfinite(dx))
    if first_dx.size:
        start = int(first_dx[0])
        adx = wilder(dx, period, start=start)
    return {"adx": adx, "plus_di": plus_di, "minus_di": minus_di}
