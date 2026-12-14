"""Market structure engine: swings, HH/HL/LH/LL, BOS, CHoCH, MSS.

Rules (all reproducible from the tape):

* A pivot is only usable after ``right`` bars have closed (``confirm_index``).
* A structural break requires a **close** beyond the level; a wick beyond the
  level without a close is recorded as an invalid ``wick_penetration``.
* BOS = break in the direction of the current structure (continuation).
* CHoCH = break against the current structure (change of character).
* MSS = a CHoCH whose break bar is also a displacement candle (body >= N ATR).
* Internal structure uses 1-left/1-right pivots; external uses the configured
  baseline (2-left/2-right by default).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, warning
from app.engines.analyzers._swings import (
    Swing,
    atr_at,
    displacement_flags,
    find_swings,
    last_two,
    sequence_labels,
    trend_from_labels,
)
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData


def detect_breaks(
    *,
    closes: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    swings: list[Swing],
    atr_values: np.ndarray,
    displacement: np.ndarray,
    digits: int = 6,
) -> dict[str, Any]:
    """Structure breaks with strict close-beyond confirmation."""
    size = int(closes.size)
    pointer = 0
    active_high: Swing | None = None
    active_low: Swing | None = None
    broken: set[int] = set()
    trend = "undetermined"
    events: list[dict[str, Any]] = []
    penetrations: list[dict[str, Any]] = []

    for index in range(size):
        # Only pivots confirmed *before* this bar can be traded against.
        while pointer < len(swings) and swings[pointer].confirm_index < index:
            swing = swings[pointer]
            if swing.kind == "high":
                active_high = swing
            else:
                active_low = swing
            pointer += 1

        if active_high is not None and active_high.index not in broken:
            level = active_high.price
            if closes[index] > level:
                broken.add(active_high.index)
                direction = "bullish"
                event_type = "CHoCH" if trend == "bearish" else "BOS"
                if event_type == "CHoCH" and displacement[index]:
                    event_type = "MSS"
                trend = "bullish"
                events.append(
                    _event(
                        event_type,
                        direction,
                        level,
                        index,
                        float(closes[index]),
                        float(highs[index]),
                        atr_values,
                        index,
                    )
                )
            elif highs[index] > level:
                penetrations.append(
                    {
                        "level": round(level, digits),
                        "direction": "bullish",
                        "index": index,
                        "close": round(float(closes[index]), digits),
                        "wick_high": round(float(highs[index]), digits),
                    }
                )

        if active_low is not None and active_low.index not in broken:
            level = active_low.price
            if closes[index] < level:
                broken.add(active_low.index)
                direction = "bearish"
                event_type = "CHoCH" if trend == "bullish" else "BOS"
                if event_type == "CHoCH" and displacement[index]:
                    event_type = "MSS"
                trend = "bearish"
                events.append(
                    _event(
                        event_type, direction, level, index, float(closes[index]), float(lows[index]), atr_values, index
                    )
                )
            elif lows[index] < level:
                penetrations.append(
                    {
                        "level": round(level, digits),
                        "direction": "bearish",
                        "index": index,
                        "close": round(float(closes[index]), digits),
                        "wick_low": round(float(lows[index]), digits),
                    }
                )

    return {
        "events": events,
        "wick_penetrations": penetrations,
        "trend": trend,
        "active_high": active_high,
        "active_low": active_low,
    }


def _event(
    event_type: str,
    direction: str,
    level: float,
    index: int,
    close: float,
    extreme: float,
    atr_values: np.ndarray,
    break_index: int,
    digits: int = 6,
) -> dict[str, Any]:
    body_atr = None
    if np.isfinite(atr_values[index]) and atr_values[index] > 0:
        body_atr = abs(close - level) / float(atr_values[index])
    return {
        "type": event_type,
        "direction": direction,
        "level": round(level, digits),
        "break_index": break_index,
        "break_close": round(close, digits),
        "extreme": round(extreme, digits),
        "distance_atr": fmt(body_atr, 3),
        "valid": True,
        "confirmation": "close_beyond_level",
    }


class MarketStructureEngine(BaseEngine):
    id = "structure.market_structure"
    name = "Market Structure"
    category = "structure"
    description = (
        "Confirmed swing pivots with HH/HL/LH/LL labelling, BOS, CHoCH, MSS, internal and external "
        "structure, plus close-validated structural breaks (wick penetrations are rejected)."
    )
    tags = ("structure", "bos", "choch", "mss")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.swing_left + config.swing_right + 10, config.atr_period + 3, 30)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        atr_values = atr_at(arrays.high, arrays.low, arrays.close, config.atr_period)
        displacement = displacement_flags(arrays.open, arrays.close, atr_values, config.displacement_atr_multiple)

        external_swings = find_swings(arrays.high, arrays.low, config.swing_left, config.swing_right)
        internal_swings = find_swings(arrays.high, arrays.low, 1, 1)

        external = self._block(arrays, external_swings, atr_values, displacement, config)
        internal = self._block(arrays, internal_swings, atr_values, displacement, config)

        warnings = []
        if len(external_swings) < 2:
            warnings.append(
                warning(
                    "few_swings",
                    "Fewer than two confirmed external pivots; structural conclusions are limited.",
                    {"swings": len(external_swings)},
                )
            )

        items = [
            evidence(
                "structure_trend",
                f"External structure is {external['trend']} ({external['last_label'] or 'no pivot sequence'}).",
                external["trend"],
            )
        ]
        if external["breaks"]:
            latest = external["breaks"][-1]
            items.append(
                evidence(
                    "structural_break",
                    f"Latest {latest['type']} was {latest['direction']} at {latest['level']} "
                    f"on a close of {latest['break_close']}.",
                    latest["type"],
                )
            )
        if external["last_swing_high"]:
            items.append(
                evidence(
                    "last_swing_high",
                    f"Last confirmed swing high is {external['last_swing_high']['price']} "
                    f"({external['last_swing_high']['time']}).",
                    external["last_swing_high"]["price"],
                )
            )
        if external["last_swing_low"]:
            items.append(
                evidence(
                    "last_swing_low",
                    f"Last confirmed swing low is {external['last_swing_low']['price']} "
                    f"({external['last_swing_low']['time']}).",
                    external["last_swing_low"]["price"],
                )
            )

        results = {
            "external": external,
            "internal": internal,
            "parameters": {"swing_left": config.swing_left, "swing_right": config.swing_right},
            "validation_rules": {
                "break_requires_close": True,
                "pivot_confirmation_delay_bars": config.swing_right,
                "displacement_atr_multiple": config.displacement_atr_multiple,
            },
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)

    def _block(
        self,
        arrays: Any,
        swings: list[Swing],
        atr_values: np.ndarray,
        displacement: np.ndarray,
        config: IndicatorConfig,
    ) -> dict[str, Any]:
        breaks = detect_breaks(
            closes=arrays.close,
            highs=arrays.high,
            lows=arrays.low,
            swings=swings,
            atr_values=atr_values,
            displacement=displacement,
        )
        labels = sequence_labels(swings)
        trend = trend_from_labels(labels)
        latest = last_two(swings)
        digits = 6

        def payload(swing: Swing | None) -> dict[str, Any] | None:
            if swing is None:
                return None
            base = swing.as_dict(arrays.times, digits)
            return base

        events = []
        for event in breaks["events"][-12:]:
            events.append(
                {
                    **event,
                    "break_time": arrays.times[event["break_index"]].isoformat(),
                    "confirmed_time": arrays.times[event["break_index"]].isoformat(),
                }
            )

        penetrations = []
        for item in breaks["wick_penetrations"][-8:]:
            penetrations.append({**item, "time": arrays.times[item["index"]].isoformat()})

        label_payload = []
        for label in labels[-12:]:
            label_payload.append(
                {
                    **label,
                    "price": round(label["price"], digits),
                    "time": arrays.times[label["index"]].isoformat(),
                }
            )

        return {
            "swings": {
                "highs": [payload(swing) for swing in swings if swing.kind == "high"][-8:],
                "lows": [payload(swing) for swing in swings if swing.kind == "low"][-8:],
                "count": len(swings),
            },
            "labels": label_payload,
            "trend": trend,
            "last_label": labels[-1]["label"] if labels else None,
            "breaks": events,
            "wick_penetrations": penetrations,
            "last_swing_high": payload(latest["high"]),
            "last_swing_low": payload(latest["low"]),
            "active_levels": {
                "unbroken_high": payload(breaks["active_high"]),
                "unbroken_low": payload(breaks["active_low"]),
            },
        }
