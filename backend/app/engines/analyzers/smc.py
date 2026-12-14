"""SMC engine: order blocks, breaker/mitigation blocks, supply and demand zones.

An order block is never "any opposing candle". It must satisfy all of:

1. A **displacement** candle (body >= ``displacement_atr_multiple`` x ATR14).
2. That candle must **break a confirmed swing extreme by close**.
3. The origin is the last opposing candle within ``ob_lookback`` bars before the
   displacement, on the correct side of the broken level.
4. The zone has not already been traded through by a close.

Strength is a documented 0..1 score built from four weighted components. It is a
ranking aid, not a probability.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt
from app.engines.analyzers._swings import atr_at, displacement_flags, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

WEIGHTS = {"displacement": 0.30, "freshness": 0.20, "touches": 0.20, "structure": 0.30}


def strength_score(
    displacement_atr: float, touches: int, age_bars: int, aligned_with_structure: bool
) -> dict[str, Any]:
    """Documented 0..1 zone score (rank, not probability)."""
    displacement_component = min(max(displacement_atr, 0.0), 3.0) / 3.0
    freshness_component = 1.0 - min(max(age_bars, 0), 100) / 100.0
    touch_component = 1.0 - min(max(touches, 0), 5) / 5.0
    structure_component = 1.0 if aligned_with_structure else 0.2
    total = (
        WEIGHTS["displacement"] * displacement_component
        + WEIGHTS["freshness"] * freshness_component
        + WEIGHTS["touches"] * touch_component
        + WEIGHTS["structure"] * structure_component
    )
    return {
        "score": round(total, 3),
        "components": {
            "displacement": round(displacement_component, 3),
            "freshness": round(freshness_component, 3),
            "touches": round(touch_component, 3),
            "structure": round(structure_component, 3),
        },
        "weights": WEIGHTS,
        "note": "Ranking score only; not a probability of success.",
    }


class SMCEngine(BaseEngine):
    id = "smc.zones"
    name = "SMC Zones"
    category = "smc"
    description = (
        "Displacement-validated order blocks, breaker blocks, mitigation blocks, supply/demand zones, "
        "zone invalidation, documented strength scoring and multi-touch analysis."
    )
    tags = ("smc", "order_block", "supply_demand")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 5, config.swing_left + config.swing_right + 10, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close, open_price = arrays.high, arrays.low, arrays.close, arrays.open
        times = arrays.times
        size = close.size
        atr_values = atr_at(high, low, close, config.atr_period)
        swings = find_swings(high, low, config.swing_left, config.swing_right)
        displacement = displacement_flags(open_price, close, atr_values, config.displacement_atr_multiple)

        swing_highs = [swing for swing in swings if swing.kind == "high"]
        swing_lows = [swing for swing in swings if swing.kind == "low"]

        def last_unbroken(kind: str, before_index: int) -> Any:
            reference = swing_highs if kind == "high" else swing_lows
            candidates = [swing for swing in reference if swing.confirm_index < before_index]
            return candidates[-1] if candidates else None

        zones: list[dict[str, Any]] = []
        for index in range(2, size):
            if not displacement[index] or not np.isfinite(atr_values[index]) or atr_values[index] <= 0:
                continue
            body_atr = float(abs(close[index] - open_price[index]) / atr_values[index])
            if close[index] > open_price[index]:
                level_swing = last_unbroken("high", index)
                if level_swing is None or close[index] <= level_swing.price:
                    continue
                origin = None
                for probe in range(index - 1, max(0, index - config.ob_lookback) - 1, -1):
                    if close[probe] < open_price[probe]:
                        origin = probe
                        break
                if origin is None:
                    continue
                zones.append(
                    self._zone(
                        "bullish_order_block",
                        origin,
                        index,
                        float(low[origin]),
                        float(high[origin]),
                        body_atr,
                        level_swing.price,
                        arrays,
                        digits,
                    )
                )
            else:
                level_swing = last_unbroken("low", index)
                if level_swing is None or close[index] >= level_swing.price:
                    continue
                origin = None
                for probe in range(index - 1, max(0, index - config.ob_lookback) - 1, -1):
                    if close[probe] > open_price[probe]:
                        origin = probe
                        break
                if origin is None:
                    continue
                zones.append(
                    self._zone(
                        "bearish_order_block",
                        origin,
                        index,
                        float(low[origin]),
                        float(high[origin]),
                        body_atr,
                        level_swing.price,
                        arrays,
                        digits,
                    )
                )

        # de-duplicate overlapping zones of the same kind near the same origin
        unique: list[dict[str, Any]] = []
        for zone in zones:
            if any(
                zone["kind"] == other["kind"] and abs(zone["origin_index"] - other["origin_index"]) <= 1
                for other in unique
            ):
                continue
            unique.append(zone)
        zones = unique

        # validation, touches, breaker and mitigation state
        for zone in zones:
            start = zone["displacement_index"] + 1
            touches = 0
            first_touch = None
            invalid_at = None
            for index in range(start, size):
                if zone["kind"] == "bullish_order_block":
                    if close[index] < zone["zone_low"]:
                        invalid_at = index
                        break
                    if low[index] <= zone["zone_high"] and high[index] >= zone["zone_low"]:
                        touches += 1
                        first_touch = first_touch or index
                else:
                    if close[index] > zone["zone_high"]:
                        invalid_at = index
                        break
                    if low[index] <= zone["zone_high"] and high[index] >= zone["zone_low"]:
                        touches += 1
                        first_touch = first_touch or index
            zone["touches"] = touches
            zone["first_touch_time"] = times[first_touch].isoformat() if first_touch is not None else None
            zone["invalidated"] = invalid_at is not None
            zone["invalidated_at"] = times[invalid_at].isoformat() if invalid_at is not None else None
            zone["valid"] = not zone["invalidated"]
            zone["age_bars"] = size - 1 - zone["displacement_index"]
            zone["mitigated"] = touches > 0 and not zone["invalidated"]

            aligned = (
                close[zone["displacement_index"]] > close[zone["origin_index"]]
                if zone["kind"] == "bullish_order_block"
                else close[zone["displacement_index"]] < close[zone["origin_index"]]
            )
            zone["strength"] = strength_score(zone["displacement_atr"], touches, zone["age_bars"], aligned)
            zone["supply_demand"] = "demand" if zone["kind"] == "bullish_order_block" else "supply"

        breakers: list[dict[str, Any]] = []
        for zone in zones:
            if not zone["invalidated"]:
                continue
            breaker_kind = "bearish_breaker" if zone["kind"] == "bullish_order_block" else "bullish_breaker"
            breakers.append(
                {
                    "kind": breaker_kind,
                    "source_kind": zone["kind"],
                    "zone_low": zone["zone_low"],
                    "zone_high": zone["zone_high"],
                    "created_time": zone["invalidated_at"],
                    "direction": "bearish" if "bearish" in breaker_kind else "bullish",
                }
            )

        demand = [zone for zone in zones if zone["kind"] == "bullish_order_block"][-6:]
        supply = [zone for zone in zones if zone["kind"] == "bearish_order_block"][-6:]
        valid = [zone for zone in zones if zone["valid"]][-8:]

        items = []
        if demand:
            items.append(
                evidence(
                    "demand_zone",
                    f"{len([z for z in demand if z['valid']])} valid demand zone(s) below current price.",
                    demand[-1]["zone_low"],
                )
            )
        if supply:
            items.append(
                evidence(
                    "supply_zone",
                    f"{len([z for z in supply if z['valid']])} valid supply zone(s).",
                    supply[-1]["zone_high"],
                )
            )
        if valid:
            best = max(valid, key=lambda zone: zone["strength"]["score"])
            items.append(
                evidence(
                    "strongest_zone",
                    f"Strongest valid zone scores {best['strength']['score']} ({best['kind']}).",
                    best["strength"]["score"],
                )
            )

        results = {
            "order_blocks": valid,
            "demand_zones": demand,
            "supply_zones": supply,
            "breakers": breakers[-6:],
            "mitigation_blocks": [zone for zone in zones if zone["mitigated"]][-6:],
            "validation_rules": {
                "requires_displacement": True,
                "displacement_atr_multiple": config.displacement_atr_multiple,
                "requires_swing_break_by_close": True,
                "origin_search_bars": config.ob_lookback,
                "invalidation": "close beyond the far side of the zone",
                "repainting": "zones are created only at the displacement close; no historical relabelling",
            },
            "scoring": {
                "weights": WEIGHTS,
                "components": {
                    "displacement": "min(body_atr, 3) / 3",
                    "freshness": "1 - min(age_bars, 100) / 100",
                    "touches": "1 - min(touches, 5) / 5",
                    "structure": "1.0 when displacement direction agrees with the zone, else 0.2",
                },
                "note": "Documented ranking score, not a probability.",
            },
            "zone_count": len(zones),
        }
        return ComputeResult(results=results, evidence=items)

    def _zone(
        self,
        kind: str,
        origin_index: int,
        displacement_index: int,
        zone_low: float,
        zone_high: float,
        body_atr: float,
        broken_level: float,
        arrays: Any,
        digits: int,
    ) -> dict[str, Any]:
        return {
            "kind": kind,
            "direction": "bullish" if kind == "bullish_order_block" else "bearish",
            "origin_index": origin_index,
            "origin_time": arrays.times[origin_index].isoformat(),
            "displacement_index": displacement_index,
            "created_time": arrays.times[origin_index].isoformat(),
            "confirmed_time": arrays.times[displacement_index].isoformat(),
            "zone_low": round(zone_low, digits),
            "zone_high": round(zone_high, digits),
            "broken_level": round(broken_level, digits),
            "displacement_atr": fmt(body_atr, 3),
            "validation": "displacement close beyond a confirmed swing level",
        }
