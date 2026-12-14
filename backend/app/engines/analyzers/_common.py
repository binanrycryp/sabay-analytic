"""Shared helpers for engine result serialisation.

Values are rounded once, here, so every engine returns JSON-safe numbers and
never NaN/inf (both are replaced by ``None`` and reported as unavailable).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import numpy as np

from app.engines.schemas import Candle, EngineEvidence, EngineWarning


def fmt(value: float | None, digits: int = 6) -> float | None:
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return round(number, digits)


def last_value(series: np.ndarray) -> float | None:
    if series.size == 0:
        return None
    value = series[-1]
    if not isinstance(value, (int, float, np.floating)):
        return None
    return float(value) if math.isfinite(value) else None


def value_at(series: np.ndarray, index: int) -> float | None:
    if index < 0 or index >= series.size:
        return None
    number = float(series[index])
    return number if math.isfinite(number) else None


def index_time(times: Sequence[datetime], index: int) -> str | None:
    if 0 <= index < len(times):
        return times[index].isoformat()
    return None


def series_points(times: Sequence[datetime], series: np.ndarray, count: int = 40) -> list[dict[str, Any]]:
    """Last ``count`` values as ``[{time, value}]`` with NaN dropped."""
    if series.size == 0:
        return []
    start = max(0, series.size - count)
    points: list[dict[str, Any]] = []
    for index in range(start, series.size):
        value = series[index]
        if not math.isfinite(float(value)):
            continue
        points.append({"time": times[index].isoformat(), "value": fmt(float(value))})
    return points


def candle_summary(candle: Candle) -> dict[str, Any]:
    return {
        "time": candle.open_time.isoformat(),
        "open": fmt(candle.open),
        "high": fmt(candle.high),
        "low": fmt(candle.low),
        "close": fmt(candle.close),
        "volume": fmt(candle.volume),
        "complete": candle.complete,
    }


def evidence(kind: str, statement: str, value: Any = None, moment: datetime | None = None) -> EngineEvidence:
    return EngineEvidence(kind=kind, statement=statement, value=value, reference_time=moment)


def warning(code: str, message: str, details: dict[str, Any] | None = None) -> EngineWarning:
    return EngineWarning(code=code, message=message, details=details)


def direction_of(close: float, reference: float) -> str:
    if close > reference:
        return "bullish"
    if close < reference:
        return "bearish"
    return "neutral"
