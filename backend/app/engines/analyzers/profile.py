"""Volume profile engine — where the market actually traded, not where it closed.

A volume profile is built by binning traded volume by price instead of by time.
This implementation uses the validated OHLCV series and spreads each bar's volume
across the price range it covered (uniform distribution inside the bar). That is
an approximation of a tick profile; it is documented as such and never presented
as exchange-grade data.

Published concepts:

* **POC** — the price bin with the most volume in the lookback.
* **Value area** — the contiguous 70 % of volume around the POC (the standard
  convention), with its high/low.
* **HVN / LVN** — high- and low-volume nodes: prices where the market accepted
  (or rejected) trade. LVNs act as fast-travel gaps.
* **Naked POC** — the POC of an earlier window that price has not revisited since.
  These are the levels traders actually watch for a return.
* **Acceptance / rejection** — whether the last bars are trading inside the value
  area (acceptance) or outside it (rejection, i.e. a potential imbalance).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, warning
from app.engines.analyzers._swings import atr_at
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

DEFAULTS = {"bins": 48, "lookback": 200, "value_area": 0.70, "node_ratio": 1.4}


def build_profile(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, volume: np.ndarray, *, bins: int
) -> dict[str, Any]:
    """Uniform-in-bar volume profile. Returns bin edges, weights and the POC."""
    lo = float(np.min(low))
    hi = float(np.max(high))
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        raise ValueError("degenerate price range")
    edges = np.linspace(lo, hi, bins + 1)
    weights = np.zeros(bins, dtype=float)

    for index in range(int(close.size)):
        bar_volume = float(volume[index])
        if bar_volume <= 0:
            continue
        bar_low, bar_high = float(low[index]), float(high[index])
        if bar_high <= bar_low:
            bar_high = bar_low + (hi - lo) * 1e-9
        first = int(np.searchsorted(edges, bar_low, side="right") - 1)
        last = int(np.searchsorted(edges, bar_high, side="right") - 1)
        first = max(0, min(first, bins - 1))
        last = max(0, min(last, bins - 1))
        if last < first:
            first, last = last, first
        span = max(1, last - first + 1)
        weights[first : last + 1] += bar_volume / span

    centres = (edges[:-1] + edges[1:]) / 2.0
    poc_index = int(np.argmax(weights))
    return {"edges": edges, "centres": centres, "weights": weights, "poc_index": poc_index, "low": lo, "high": hi}


def value_area(weights: np.ndarray, poc_index: int, fraction: float) -> set[int]:
    """Contiguous bins around the POC until ``fraction`` of total volume is covered."""
    weights = np.asarray(weights, dtype=float)
    total = float(np.sum(weights))
    if total <= 0:
        return {poc_index}
    target = total * fraction
    covered = float(weights[poc_index])
    low_index = high_index = poc_index
    size = int(weights.size)
    while covered < target and (low_index > 0 or high_index < size - 1):
        below = float(weights[low_index - 1]) if low_index > 0 else -1.0
        above = float(weights[high_index + 1]) if high_index < size - 1 else -1.0
        if above >= below:
            high_index += 1
            covered += max(above, 0.0)
        else:
            low_index -= 1
            covered += max(below, 0.0)
    return set(range(low_index, high_index + 1))


class VolumeProfileEngine(BaseEngine):
    id = "volume.profile"
    name = "Volume Profile"
    category = "volume"
    description = (
        "Volume-at-price profile: POC, 70% value area, high/low volume nodes, naked POC and "
        "acceptance versus rejection. Uniform-in-bar approximation, stated as such."
    )
    tags = ("volume", "profile", "poc", "value_area", "hvn", "lvn")
    min_bars = 60

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 20, 60)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        bins = max(12, int(params["bins"]))
        lookback = max(30, int(params["lookback"]))
        fraction = float(params["value_area"])

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close, volume = arrays.high, arrays.low, arrays.close, arrays.volume
        times = arrays.times
        size = int(close.size)

        if not np.any(volume > 0):
            return ComputeResult(
                results={"available": False, "reason": "No volume in this feed; a profile would be fiction."},
                evidence=[
                    evidence(
                        "volume.profile_unavailable",
                        "Volume is zero for every bar, so no volume-at-price profile is published.",
                        None,
                        times[-1],
                    )
                ],
                warnings=[warning("no_volume", "This feed carries no trade volume.")],
            )

        start = max(0, size - lookback)
        window = slice(start, size)
        profile = build_profile(high[window], low[window], close[window], volume[window], bins=bins)
        weights, centres = profile["weights"], profile["centres"]
        poc_index = profile["poc_index"]
        total = float(np.sum(weights))
        va_bins = value_area(weights, poc_index, fraction)
        va_low = float(min(centres[index] for index in va_bins))
        va_high = float(max(centres[index] for index in va_bins))
        price = float(close[-1])

        mean_weight = total / float(bins)
        hvn, lvn = [], []
        for index in range(bins):
            ratio = float(weights[index]) / mean_weight if mean_weight > 0 else 0.0
            entry = {"price": round(float(centres[index]), digits), "volume_ratio": round(ratio, 2)}
            if ratio >= float(params["node_ratio"]):
                hvn.append(entry)
            elif ratio <= 1.0 / float(params["node_ratio"]):
                lvn.append(entry)

        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))

        # naked POC: the POC of the older half of the window, if never revisited
        naked: dict[str, Any] | None = None
        if size - start >= lookback // 2:
            older = slice(start, start + max(20, (size - start) // 2))
            older_profile = build_profile(high[older], low[older], close[older], volume[older], bins=bins)
            older_poc = float(older_profile["centres"][older_profile["poc_index"]])
            afterwards = slice(start + max(20, (size - start) // 2), size)
            touched = bool(
                np.any(low[afterwards] <= older_poc) and np.any(high[afterwards] >= older_poc)
            )
            if not touched:
                naked = {
                    "price": round(older_poc, digits),
                    "distance_atr": round(abs(older_poc - price) / atr_now, 3) if atr_now else None,
                }

        inside_value = va_low <= price <= va_high
        above_value = price > va_high
        results: dict[str, Any] = {
            "available": True,
            "method": (
                "Uniform-in-bar volume distribution over the price range of each candle. "
                "An approximation of a tick profile, not exchange-grade volume-at-price."
            ),
            "parameters": {"bins": bins, "lookback": lookback, "value_area": fraction},
            "bars": int(close.size - start),
            "poc": round(float(centres[poc_index]), digits),
            "poc_volume_ratio": round(float(weights[poc_index]) / mean_weight, 2) if mean_weight else None,
            "value_area": {"low": round(va_low, digits), "high": round(va_high, digits), "coverage": fraction},
            "price": round(price, digits),
            "position": {
                "state": "inside_value" if inside_value else ("above_value" if above_value else "below_value"),
                "distance_to_poc_atr": round(abs(price - float(centres[poc_index])) / atr_now, 3) if atr_now else None,
                "acceptance": "accepted" if inside_value else "rejected_outside_value",
            },
            "hvn": sorted(hvn, key=lambda item: -item["volume_ratio"])[:4],
            "lvn": sorted(lvn, key=lambda item: item["volume_ratio"])[:4],
            "naked_poc": naked,
            "profile": [
                {"price": round(float(centres[i]), digits), "volume_ratio": round(float(weights[i]) / mean_weight, 2)}
                for i in range(bins)
            ],
        }

        findings = [
            evidence(
                "volume.poc",
                f"POC at {results['poc']} with {results['poc_volume_ratio']}× average bin volume; "
                f"value area {results['value_area']['low']}–{results['value_area']['high']}.",
                results["poc"],
                times[-1],
            )
        ]
        if not inside_value:
            findings.append(
                evidence(
                    "volume.rejection",
                    f"Price {results['price']} is {results['position']['state'].replace('_', ' ')} — "
                    "trading outside the accepted value area.",
                    results["price"],
                    times[-1],
                )
            )
        if naked is not None:
            findings.append(
                evidence(
                    "volume.naked_poc",
                    f"Unvisited POC at {naked['price']} ({naked['distance_atr']} ATR away).",
                    naked["price"],
                    times[-1],
                )
            )
        if lvn:
            findings.append(
                evidence(
                    "volume.lvn",
                    f"{len(lvn)} low-volume node(s): fast-travel prices where the market did not accept trade.",
                    len(lvn),
                    times[-1],
                )
            )
        return ComputeResult(results=results, evidence=findings)


__all__ = ["DEFAULTS", "VolumeProfileEngine", "build_profile", "value_area"]
