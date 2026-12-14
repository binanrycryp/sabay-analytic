"""SNR confluence engine — role reversal, round numbers and level agreement.

`levels.support_resistance` already publishes clustered pivot zones. This engine
answers a different question: **which of the nearby levels are actually worth
watching**, and *why*. It combines independent sources and reports agreement
instead of repeating the same pivot twice:

* **Role reversal** — a zone that was resistance, was broken by a close, and has
  since been tested from above (or the mirror). That is different information
  from "a pivot is near price".
* **Round numbers** — psychological levels derived from the instrument's price
  precision (e.g. 2400.00, 2400.50 for a 2-digit metal). They are cheap, always
  present, and price genuinely reacts around them.
* **Confluence** — how many independent sources agree at this price (±¼ ATR):
  pivots, round numbers, the Bollinger basis, and the session VWAP.
* **Freshness** — a zone that has not been re-tested since it formed is cleaner
  than one that has been chopped through five times. Published as a count.

Nothing here predicts direction. The output is a ranked map of levels plus the
distance in ATR, so a human (or the gate) can decide whether a level is close
enough to matter.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, index_time, warning
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators.volatility import bollinger
from app.engines.schemas import MarketData

DEFAULTS = {"max_levels": 6, "round_step_multiple": 1.0, "confluence_atr": 0.25}


class SNRConfluenceEngine(BaseEngine):
    id = "snr.confluence"
    name = "SNR Confluence"
    category = "snr"
    description = (
        "Support/resistance role reversal, psychological round numbers, and a confluence score that "
        "counts independent level sources per price zone."
    )
    tags = ("snr", "support", "resistance", "role_reversal", "confluence")
    min_bars = 60

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 20, config.swing_left + config.swing_right + 30, 60)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        max_levels = int(params["max_levels"])

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close = arrays.high, arrays.low, arrays.close
        times = arrays.times
        size = int(close.size)
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))
        if not np.isfinite(atr_now) or atr_now <= 0:
            raise ValueError("ATR unavailable; cannot measure level distance")
        price = float(close[-1])
        tolerance = atr_now * float(params["confluence_atr"])

        # --- pivot levels (confirmed only) --------------------------------
        swings = find_swings(high, low, config.swing_left, config.swing_right)
        pivot_levels = [{"price": s.price, "index": s.confirm_index, "source": f"pivot_{s.kind}"} for s in swings]

        # --- role reversal -------------------------------------------------
        reversals: list[dict[str, Any]] = []
        for swing in swings:
            if swing.kind == "high":
                # broken by a close after confirmation, then tested from above
                for index in range(swing.confirm_index, size):
                    if close[index] > swing.price:
                        after = [
                            i
                            for i in range(index + 1, size)
                            if low[i] <= swing.price * 1.0 + tolerance and close[i] >= swing.price - tolerance
                        ]
                        if after:
                            reversals.append(
                                {
                                    "former": "resistance",
                                    "now": "support",
                                    "price": fmt(swing.price, digits),
                                    "broken_index": index,
                                    "broken_time": index_time(times, index),
                                    "retest_index": after[-1],
                                    "retest_time": index_time(times, after[-1]),
                                    "held": bool(close[-1] >= swing.price - tolerance),
                                }
                            )
                        break
            else:
                for index in range(swing.confirm_index, size):
                    if close[index] < swing.price:
                        after = [
                            i
                            for i in range(index + 1, size)
                            if high[i] >= swing.price - tolerance and close[i] <= swing.price + tolerance
                        ]
                        if after:
                            reversals.append(
                                {
                                    "former": "support",
                                    "now": "resistance",
                                    "price": fmt(swing.price, digits),
                                    "broken_index": index,
                                    "broken_time": index_time(times, index),
                                    "retest_index": after[-1],
                                    "retest_time": index_time(times, after[-1]),
                                    "held": bool(close[-1] <= swing.price + tolerance),
                                }
                            )
                        break

        # --- round numbers -------------------------------------------------
        step = 10 ** (-min(digits, 2)) * float(params["round_step_multiple"])
        if step <= 0:
            step = 0.01
        base = round(price / step) * step
        round_levels = [base + step * k for k in (-2, -1, 0, 1, 2)]

        # --- other independent sources -------------------------------------
        _upper, basis, _lower, _width, _pb = bollinger(close, config.bb_period, config.bb_std)
        bb_basis = float(basis[-1]) if np.isfinite(basis[-1]) else None
        typical = (high + low + close) / 3.0
        volume = arrays.volume
        with np.errstate(invalid="ignore", divide="ignore"):
            vwap = float(np.sum(typical * volume) / np.sum(volume)) if np.sum(volume) > 0 else None

        # --- build candidate zones -----------------------------------------
        candidates: list[dict[str, Any]] = []
        for level in pivot_levels:
            candidates.append({"price": level["price"], "source": "pivot", "index": level["index"]})
        for level in round_levels:
            candidates.append({"price": float(level), "source": "round_number", "index": size - 1})
        if bb_basis is not None:
            candidates.append({"price": bb_basis, "source": "bb_basis", "index": size - 1})
        if vwap is not None:
            candidates.append({"price": vwap, "source": "vwap", "index": size - 1})

        candidates.sort(key=lambda item: item["price"])
        clusters: list[list[dict[str, Any]]] = []
        for item in candidates:
            if clusters and abs(item["price"] - clusters[-1][-1]["price"]) <= tolerance:
                clusters[-1].append(item)
            else:
                clusters.append([item])

        zones: list[dict[str, Any]] = []
        for cluster in clusters:
            prices = [item["price"] for item in cluster]
            centre = sum(prices) / len(prices)
            sources = sorted({item["source"] for item in cluster})
            touches = int(np.sum(np.abs(close - centre) <= tolerance))
            reversal = next(
                (r for r in reversals if abs(float(r["price"]) - centre) <= tolerance),
                None,
            )
            reversal_note = None
            if reversal is not None:
                reversal_note = f"{reversal['former']} → {reversal['now']}"
                if "role_reversal" not in sources:
                    sources.append("role_reversal")
            zones.append(
                {
                    "centre": round(centre, digits),
                    "low": round(min(prices) - tolerance, digits),
                    "high": round(max(prices) + tolerance, digits),
                    "sources": sources,
                    "source_count": len(sources),
                    "touches": touches,
                    "side": "resistance" if centre > price else ("support" if centre < price else "at_price"),
                    "distance_atr": round(abs(centre - price) / atr_now, 3),
                    "reversal": reversal_note,
                }
            )

        zones.sort(key=lambda zone: (zone["distance_atr"], -zone["source_count"]))
        nearest = zones[:max_levels]
        above = [zone for zone in zones if zone["centre"] > price][:3]
        below = [zone for zone in zones if zone["centre"] < price][:3]

        stars = [
            zone for zone in nearest if zone["source_count"] >= 2 or zone["reversal"] is not None
        ]

        findings = []
        if stars:
            best = stars[0]
            findings.append(
                evidence(
                    "snr.confluence",
                    f"{best['source_count']} independent sources agree near {best['centre']} "
                    f"({', '.join(best['sources'])}), {best['distance_atr']} ATR away.",
                    best["centre"],
                    times[-1],
                )
            )
        if reversals:
            latest = reversals[-1]
            findings.append(
                evidence(
                    "snr.role_reversal",
                    f"{latest['price']} flipped from {latest['former']} to {latest['now']} and was re-tested.",
                    float(latest["price"]),
                    times[-1],
                )
            )
        if not findings:
            findings.append(
                evidence("snr.no_confluence", "No nearby level is confirmed by more than one source.", None, times[-1])
            )

        results: dict[str, Any] = {
            "price": round(price, digits),
            "atr": round(atr_now, digits),
            "tolerance": round(tolerance, digits),
            "nearest": nearest,
            "resistance": above,
            "support": below,
            "reversals": reversals[-3:],
            "round_numbers": [round(level, digits) for level in round_levels],
            "confluence_zones": len(stars),
            "method": (
                "Levels from confirmed pivots, round numbers, the Bollinger basis and session VWAP. "
                "A zone counts a source once; role reversal is verified by a break-and-retest, not by proximity."
            ),
        }

        warnings = []
        if len(swings) < 4:
            warnings.append(warning("few_pivots", "Only a few confirmed pivots; levels are thin for this window."))
        if np.all(volume == 0):
            warnings.append(
                warning("no_volume", "No volume in this feed; VWAP is unavailable and confluence is thinner.")
            )

        return ComputeResult(results=results, evidence=findings, warnings=warnings)


__all__ = ["DEFAULTS", "SNRConfluenceEngine"]
