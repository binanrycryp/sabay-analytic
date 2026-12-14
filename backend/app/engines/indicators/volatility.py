"""Volatility indicators: True Range, ATR, Bollinger Bands, historical volatility."""

from __future__ import annotations

import numpy as np

from app.engines.indicators.numeric import rolling_std, sma, wilder


def true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    """True Range. Bar 0 has no previous close, so its TR is ``high - low``."""
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    out = np.full(close.shape, np.nan)
    if close.size == 0:
        return out
    out[0] = high[0] - low[0]
    if close.size > 1:
        previous_close = close[:-1]
        out[1:] = np.maximum.reduce(
            [high[1:] - low[1:], np.abs(high[1:] - previous_close), np.abs(low[1:] - previous_close)]
        )
    return out


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    """Wilder ATR. First value is the mean of TR[1 .. period]."""
    return wilder(true_range(high, low, close), period, start=1)


def bollinger(
    close: np.ndarray, period: int, multiplier: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Bollinger Bands.

    Basis: SMA. Dispersion: **population** standard deviation (ddof=0) of the
    same window, which is the original Bollinger convention. Width is the upper
    minus lower band; %B is position inside the bands.
    """
    basis = sma(close, period)
    deviation = rolling_std(close, period, ddof=0)
    upper = basis + multiplier * deviation
    lower = basis - multiplier * deviation
    width = upper - lower
    with np.errstate(divide="ignore", invalid="ignore"):
        percent_b = np.where(width > 0, (close - lower) / width, np.nan)
    return upper, basis, lower, width, percent_b


def historical_volatility(close: np.ndarray, lookback: int, annualisation: int = 252) -> np.ndarray:
    """Annualised volatility of log returns, in percent.

    Uses the sample standard deviation (ddof=1) of the trailing ``lookback``
    log returns, scaled by ``sqrt(annualisation)``.
    """
    close = np.asarray(close, dtype=float)
    out = np.full(close.shape, np.nan)
    if close.size <= lookback:
        return out
    returns = np.diff(np.log(close))
    deviations = rolling_std(returns, lookback, ddof=1)
    # returns[i] belongs to candle i+1, so the first full window ends at index `lookback`.
    out[lookback:] = deviations[lookback - 1 :] * np.sqrt(annualisation) * 100.0
    return out


def atr_percentile(atr_values: np.ndarray, lookback: int) -> float | None:
    """Percentile rank of the latest ATR inside its trailing window."""
    valid = atr_values[np.isfinite(atr_values)][-lookback:]
    if valid.size < max(10, lookback // 2):
        return None
    latest = float(valid[-1])
    return float((valid <= latest).sum() / valid.size)


def volatility_state(atr_values: np.ndarray, lookback: int, high: float, low: float) -> dict[str, object]:
    """Deterministic volatility classification from the ATR percentile."""
    percentile = atr_percentile(atr_values, lookback)
    latest = None
    finite = atr_values[np.isfinite(atr_values)]
    if finite.size:
        latest = float(finite[-1])
    if percentile is None:
        state = "unknown"
    elif percentile >= high:
        state = "high_volatility"
    elif percentile <= low:
        state = "low_volatility"
    else:
        state = "normal_volatility"
    return {"state": state, "atr_percentile": percentile, "atr": latest}
