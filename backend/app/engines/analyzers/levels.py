"""Support and resistance engine with a documented strength score.

Levels are clusters of confirmed swing pivots. Clustering tolerance is
``ATR * sr_cluster_tolerance_atr``. A level needs at least ``sr_min_reactions``
pivots to be published — weak single-touch levels are dropped.

Strength is a ranking score in [0, 1] built from four weighted components; it is
**not** a probability and must never be presented as one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

WEIGHTS = {"reactions": 0.45, "touches": 0.25, "recency": 0.20, "tightness": 0.10}


class LevelsEngine(BaseEngine):
    id = "levels.support_resistance"
    name = "Support & Resistance"
    category = "levels"
    description = (
        "Clustered confirmed pivots, reaction counting, zone boundaries, last-tested time, breakout state "
        "and a documented strength score."
    )
    tags = ("levels", "support", "resistance")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 5, config.swing_left + config.swing_right + 10, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close = arrays.high, arrays.low, arrays.close
        times = arrays.times
        size = close.size
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))
        tolerance = max(atr_now * config.sr_cluster_tolerance_atr, 1e-9)

        swings = find_swings(high, low, config.swing_left, config.swing_right)
        if not swings:
            from app.engines.errors import InsufficientDataError

            raise InsufficientDataError("No confirmed swing pivots in the supplied window.")

        ordered = sorted(swings, key=lambda swing: swing.price)
        clusters: list[list[Any]] = []
        for swing in ordered:
            if clusters and abs(swing.price - clusters[-1][-1].price) <= tolerance:
                clusters[-1].append(swing)
            else:
                clusters.append([swing])

        current_price = float(close[-1])
        levels: list[dict[str, Any]] = []
        for cluster in clusters:
            reactions = len(cluster)
            if reactions < config.sr_min_reactions:
                continue
            prices = [swing.price for swing in cluster]
            level = float(np.mean(prices))
            width = float(max(prices) - min(prices))
            zone_low = level - tolerance / 2.0
            zone_high = level + tolerance / 2.0

            touches = int(np.sum((high >= zone_low) & (low <= zone_high)))
            creation_index = min(swing.index for swing in cluster)
            last_swing_index = max(swing.index for swing in cluster)
            last_test_indices = np.flatnonzero((high >= zone_low) & (low <= zone_high))
            last_test_index = int(last_test_indices[-1]) if last_test_indices.size else last_swing_index
            age = size - 1 - creation_index

            broken = False
            broken_at = None
            for index in range(last_swing_index, size):
                if close[index] > zone_high + tolerance or close[index] < zone_low - tolerance:
                    broken = True
                    broken_at = index
                    break

            reactions_component = min(reactions, 5) / 5.0
            touches_component = min(touches, 10) / 10.0
            recency_component = 1.0 - min(age, 200) / 200.0
            tightness_component = 1.0 - min(width / max(tolerance, 1e-9), 1.0)
            score = (
                WEIGHTS["reactions"] * reactions_component
                + WEIGHTS["touches"] * touches_component
                + WEIGHTS["recency"] * recency_component
                + WEIGHTS["tightness"] * tightness_component
            )

            levels.append(
                {
                    "kind": "resistance" if level > current_price else "support",
                    "level": round(level, digits),
                    "zone_low": round(zone_low, digits),
                    "zone_high": round(zone_high, digits),
                    "reactions": reactions,
                    "touches": touches,
                    "created_time": times[creation_index].isoformat(),
                    "last_tested_time": times[last_test_index].isoformat(),
                    "broken": broken,
                    "broken_time": times[broken_at].isoformat() if broken_at is not None else None,
                    "distance_atr": round(abs(level - current_price) / atr_now, 3) if atr_now else None,
                    "strength": {
                        "score": round(score, 3),
                        "components": {
                            "reactions": round(reactions_component, 3),
                            "touches": round(touches_component, 3),
                            "recency": round(recency_component, 3),
                            "tightness": round(tightness_component, 3),
                        },
                        "weights": WEIGHTS,
                        "note": "Ranking score only; not a probability.",
                    },
                }
            )

        levels.sort(key=lambda item: (-item["strength"]["score"], abs(item["level"] - current_price)))
        levels = levels[: config.sr_max_levels]

        supports = [level for level in levels if level["kind"] == "support"][:6]
        resistances = [level for level in levels if level["kind"] == "resistance"][:6]
        overlaps = [
            {"support": support["level"], "resistance": resistance["level"]}
            for support in supports
            for resistance in resistances
            if abs(support["level"] - resistance["level"]) <= tolerance
        ]

        items = []
        if resistances:
            nearest = min(resistances, key=lambda level: abs(level["level"] - current_price))
            items.append(
                evidence(
                    "nearest_resistance",
                    f"Nearest resistance is {nearest['level']} "
                    f"({nearest['reactions']} reactions, score {nearest['strength']['score']}).",
                    nearest["level"],
                )
            )
        if supports:
            nearest = min(supports, key=lambda level: abs(level["level"] - current_price))
            items.append(
                evidence(
                    "nearest_support",
                    f"Nearest support is {nearest['level']} "
                    f"({nearest['reactions']} reactions, score {nearest['strength']['score']}).",
                    nearest["level"],
                )
            )

        results = {
            "levels": levels,
            "supports": supports,
            "resistances": resistances,
            "overlap": overlaps,
            "current_price": round(current_price, digits),
            "cluster_tolerance": round(tolerance, digits),
            "methodology": {
                "source": "confirmed swing pivots only",
                "cluster_tolerance_atr": config.sr_cluster_tolerance_atr,
                "min_reactions": config.sr_min_reactions,
                "max_levels": config.sr_max_levels,
                "score_weights": WEIGHTS,
                "score_note": "Documented ranking score, not a statistical probability.",
            },
        }
        return ComputeResult(results=results, evidence=items)
