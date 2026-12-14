"""Volume indicators: average, relative volume, spikes, expansion, trend, confirmation.

Volume is only meaningful relative to the same feed: a tick-volume series from a
retail FX broker is not comparable with exchange volume from a crypto venue.
``MarketData.volume_kind`` records which one is in use and every output repeats it.
"""

from __future__ import annotations

import numpy as np

from app.engines.indicators.numeric import sma


def volume_sma(volume: np.ndarray, period: int) -> np.ndarray:
    return sma(volume, period)


def relative_volume(volume: np.ndarray, period: int) -> np.ndarray:
    """Current volume divided by the average of the **previous** ``period`` bars.

    The current bar is excluded from its own baseline, which is the standard
    relative-volume convention. NaN when the baseline is missing or zero.
    """
    volume = np.asarray(volume, dtype=float)
    out = np.full(volume.shape, np.nan)
    if volume.size <= period:
        return out
    baseline = volume_sma(volume, period)[period - 1 : -1]  # average ending on the previous bar
    numerator = volume[period:]
    with np.errstate(divide="ignore", invalid="ignore"):
        ratios = np.where(baseline > 0, numerator / baseline, np.nan)
    out[period:] = ratios
    return out


def flags(relative: np.ndarray, spike: float, expansion: float, contraction: float) -> dict[str, np.ndarray]:
    return {
        "spike": relative >= spike,
        "expansion": relative >= expansion,
        "contraction": (relative <= contraction) & np.isfinite(relative),
    }


def volume_trend(average: np.ndarray, lookback: int, tolerance: float = 0.05) -> str:
    """Compare the latest average against the average ``lookback`` bars earlier."""
    finite = np.flatnonzero(np.isfinite(average))
    if finite.size <= lookback:
        return "unknown"
    latest = float(average[finite[-1]])
    earlier = float(average[finite[-1] - lookback])
    if earlier <= 0:
        return "unknown"
    change = latest / earlier - 1.0
    if change > tolerance:
        return "rising"
    if change < -tolerance:
        return "falling"
    return "flat"


def confirmation(
    open_price: np.ndarray,
    close: np.ndarray,
    relative: np.ndarray,
    period: int,
) -> dict[str, object]:
    """Does volume support the most recent candle's direction?

    A bar confirms when its body direction agrees with relative volume above 1.0
    (above-average participation). This is a descriptive flag, not a signal.
    """
    if relative.size == 0 or not np.isfinite(relative[-1]):
        return {"state": "unavailable", "relative_volume": None, "direction": "unknown"}
    direction = "bullish" if close[-1] > open_price[-1] else "bearish" if close[-1] < open_price[-1] else "flat"
    relative_now = float(relative[-1])
    state = "confirmed" if relative_now >= 1.0 and direction != "flat" else "not_confirmed"
    return {
        "state": state,
        "relative_volume": relative_now,
        "direction": direction,
        "average_period": period,
    }
