"""Confirmed swing pivots — the single source of structural truth.

A pivot at bar ``i`` is only *confirmed* once ``right`` bars after it have
closed. Nothing in the library may use a pivot before ``confirm_index``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.engines.indicators.volatility import atr as atr_series


@dataclass(frozen=True, slots=True)
class Swing:
    kind: str  # "high" | "low"
    index: int
    price: float
    confirm_index: int

    def as_dict(self, times: list, digits: int = 6) -> dict:
        return {
            "kind": self.kind,
            "price": round(self.price, digits),
            "index": self.index,
            "time": times[self.index].isoformat() if self.index < len(times) else None,
            "confirm_index": self.confirm_index,
            "confirm_time": times[self.confirm_index].isoformat() if self.confirm_index < len(times) else None,
        }


def find_swings(high: np.ndarray, low: np.ndarray, left: int, right: int) -> list[Swing]:
    """Confirmed pivots, oldest first.

    A swing high at ``i`` requires ``high[i]`` strictly greater than the ``left``
    preceding highs and greater than or equal to the ``right`` following highs.
    Strict-greater on the left makes ties resolve to the first pivot, so the same
    tape always yields the same pivots.
    """
    swings: list[Swing] = []
    size = int(high.size)
    for index in range(left, size - right):
        left_slice = high[index - left : index]
        right_slice = high[index + 1 : index + 1 + right]
        if (
            left_slice.size == left
            and right_slice.size == right
            and high[index] > left_slice.max()
            and high[index] >= right_slice.max()
        ):
            swings.append(Swing("high", index, float(high[index]), index + right))
        left_low = low[index - left : index]
        right_low = low[index + 1 : index + 1 + right]
        if (
            left_low.size == left
            and right_low.size == right
            and low[index] < left_low.min()
            and low[index] <= right_low.min()
        ):
            swings.append(Swing("low", index, float(low[index]), index + right))
    swings.sort(key=lambda swing: swing.index)
    return swings


def atr_at(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int) -> np.ndarray:
    return atr_series(high, low, close, period)


def last_two(swings: list[Swing]) -> dict[str, Swing | None]:
    highs = [s for s in swings if s.kind == "high"]
    lows = [s for s in swings if s.kind == "low"]
    return {
        "high": highs[-1] if highs else None,
        "low": lows[-1] if lows else None,
    }


def sequence_labels(swings: list[Swing]) -> list[dict]:
    """Label each pivot against the previous pivot of the same kind."""
    labels: list[dict] = []
    previous: dict[str, Swing] = {}
    for swing in swings:
        prior = previous.get(swing.kind)
        label = swing.kind.upper()
        if prior is not None:
            if swing.kind == "high":
                label = "HH" if swing.price > prior.price else "LH"
            else:
                label = "HL" if swing.price > prior.price else "LL"
        labels.append(
            {
                "label": label,
                "kind": swing.kind,
                "index": swing.index,
                "price": swing.price,
                "previous_price": prior.price if prior else None,
            }
        )
        previous[swing.kind] = swing
    return labels


def trend_from_labels(labels: list[dict]) -> str:
    """Bullish = higher highs and higher lows; bearish = lower highs and lower lows."""
    recent = labels[-8:]
    highs = [item["label"] for item in recent if item["kind"] == "high"]
    lows = [item["label"] for item in recent if item["kind"] == "low"]
    if not highs or not lows:
        return "undetermined"
    if all(label == "HH" for label in highs[-2:]) and all(label == "HL" for label in lows[-2:]):
        return "bullish"
    if all(label == "LH" for label in highs[-2:]) and all(label == "LL" for label in lows[-2:]):
        return "bearish"
    if highs[-1] == "HH" or lows[-1] == "HL":
        return "bullish_bias"
    if highs[-1] == "LH" or lows[-1] == "LL":
        return "bearish_bias"
    return "ranging"


def displacement_flags(
    open_price: np.ndarray, close: np.ndarray, atr_values: np.ndarray, multiple: float
) -> np.ndarray:
    """Bars whose body is at least ``multiple`` ATRs (confirmed at the close)."""
    body = np.abs(close - open_price)
    flags = np.zeros(close.shape, dtype=bool)
    valid = np.isfinite(atr_values) & (atr_values > 0)
    flags[valid] = body[valid] >= multiple * atr_values[valid]
    return flags
