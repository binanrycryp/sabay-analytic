"""Wyckoff engine — ranges, springs, upthrusts and the phase the tape is in.

Wyckoff describes accumulation and distribution as a *range* with tests at its
edges. This engine only claims what a price series supports:

* **Trading range** — the recent window whose height stays inside
  ``range_atr_multiple`` × ATR14. Without a range, none of the events below can
  be detected, and the engine says so instead of inventing a phase.
* **Spring** — price trades below the range low and closes back inside it. It is
  the classic accumulation test, and its low is the invalidation.
* **Upthrust** — the mirror: trades above the range high and closes back inside.
* **Sign of strength (SOS)** — a close above the range high on expanded volume.
* **Sign of weakness (SOW)** — a close below the range low on expanded volume.
* **Phase lean** — ``accumulation`` / ``distribution`` / ``markup`` / ``markdown``
  / ``range``, chosen by the *last confirmed event*, not by opinion.

What this engine deliberately does not do: it cannot see the "composite operator",
it cannot label Wyckoff sub-phases (A–E) from OHLCV alone with any honesty, and it
never predicts the direction of the eventual break.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, index_time, warning
from app.engines.analyzers._swings import atr_at
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators.volume import relative_volume
from app.engines.schemas import MarketData

DEFAULTS = {"range_bars": 40, "range_atr_multiple": 4.0, "volume_expansion": 1.3}


class WyckoffEngine(BaseEngine):
    id = "wyckoff.phase"
    name = "Wyckoff Phase"
    category = "wyckoff"
    description = (
        "Trading-range detection with spring, upthrust, sign of strength/weakness and a phase "
        "lean derived from the last confirmed event. No composite-operator claims."
    )
    tags = ("wyckoff", "spring", "upthrust", "accumulation", "distribution")
    min_bars = 80

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 40, 80)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        range_bars = max(20, int(params["range_bars"]))
        multiple = float(params["range_atr_multiple"])
        expansion = float(params["volume_expansion"])

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close, volume = arrays.high, arrays.low, arrays.close, arrays.volume
        times = arrays.times
        size = int(close.size)
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))
        if not np.isfinite(atr_now) or atr_now <= 0:
            raise ValueError("ATR unavailable; range height cannot be normalised")

        # The range is measured on the window *before* the most recent bars, so a
        # spring/upthrust is detected against a range that already existed.
        probe = min(6, max(2, range_bars // 6))
        if size < range_bars + probe + 5:
            raise ValueError("not enough bars to separate the range from its test")

        rng_high = float(np.max(high[-range_bars - probe : -probe]))
        rng_low = float(np.min(low[-range_bars - probe : -probe]))
        height_atr = (rng_high - rng_low) / atr_now
        in_range = height_atr <= multiple

        rel_volume = relative_volume(volume, config.volume_sma_period)
        events: list[dict[str, Any]] = []
        for index in range(size - probe, size):
            rel = float(rel_volume[index]) if np.isfinite(rel_volume[index]) else None
            if low[index] < rng_low and close[index] > rng_low:
                events.append(
                    {
                        "kind": "spring",
                        "index": index,
                        "time": index_time(times, index),
                        "level": round(rng_low, digits),
                        "extreme": round(float(low[index]), digits),
                        "volume_ratio": round(rel, 2) if rel else None,
                        "invalidation": round(float(low[index]), digits),
                    }
                )
            if high[index] > rng_high and close[index] < rng_high:
                events.append(
                    {
                        "kind": "upthrust",
                        "index": index,
                        "time": index_time(times, index),
                        "level": round(rng_high, digits),
                        "extreme": round(float(high[index]), digits),
                        "volume_ratio": round(rel, 2) if rel else None,
                        "invalidation": round(float(high[index]), digits),
                    }
                )
            if close[index] > rng_high and (rel is None or rel >= expansion):
                events.append(
                    {
                        "kind": "sos",
                        "index": index,
                        "time": index_time(times, index),
                        "level": round(rng_high, digits),
                        "volume_ratio": round(rel, 2) if rel else None,
                        "invalidation": round(rng_low, digits),
                    }
                )
            if close[index] < rng_low and (rel is None or rel >= expansion):
                events.append(
                    {
                        "kind": "sow",
                        "index": index,
                        "time": index_time(times, index),
                        "level": round(rng_low, digits),
                        "volume_ratio": round(rel, 2) if rel else None,
                        "invalidation": round(rng_high, digits),
                    }
                )

        last_event = events[-1]["kind"] if events else None
        phase_map = {
            "spring": "accumulation",
            "upthrust": "distribution",
            "sos": "markup",
            "sow": "markdown",
            None: "range" if in_range else "trending_outside_range",
        }
        phase = phase_map[last_event]
        bias = {
            "accumulation": "bullish",
            "distribution": "bearish",
            "markup": "bullish",
            "markdown": "bearish",
            "range": "neutral",
            "trending_outside_range": "neutral",
        }[phase]

        price = float(close[-1])
        results: dict[str, Any] = {
            "range": {
                "high": round(rng_high, digits),
                "low": round(rng_low, digits),
                "height_atr": round(height_atr, 2),
                "max_height_atr": multiple,
                "in_range": bool(in_range),
                "verified_on_bars": range_bars,
            },
            "price": round(price, digits),
            "position_in_range": (
                round((price - rng_low) / (rng_high - rng_low), 3) if rng_high > rng_low else None
            ),
            "events": events[-4:],
            "last_event": last_event,
            "phase": phase,
            "bias": bias,
            "invalidation": events[-1]["invalidation"] if events else None,
            "method": (
                "Range height normalised by ATR14; events need a close back inside the range (tests) or an "
                "expanded-volume close outside it (SOS/SOW). Sub-phases are not claimed from OHLCV."
            ),
        }

        findings = []
        if not in_range:
            findings.append(
                evidence(
                    "wyckoff.no_range",
                    f"Window height is {round(height_atr, 2)} ATR ({multiple} allowed): no Wyckoff range to test.",
                    round(height_atr, 2),
                    times[-1],
                )
            )
        if last_event is not None:
            detail = results["events"][-1]
            findings.append(
                evidence(
                    f"wyckoff.{last_event}",
                    f"{last_event.upper()} at {detail.get('extreme', detail.get('level'))} "
                    f"against range {results['range']['low']}–{results['range']['high']}; "
                    f"phase lean {phase}.",
                    detail.get("level"),
                    times[-1],
                )
            )
        elif in_range:
            findings.append(
                evidence(
                    "wyckoff.range",
                    f"Price is inside a {round(height_atr, 2)} ATR range with no test or break yet.",
                    round(height_atr, 2),
                    times[-1],
                )
            )

        warnings = []
        if not np.any(volume > 0):
            warnings.append(
                warning(
                    "no_volume",
                    "No volume in this feed: SOS/SOW cannot require expansion, so they are reported on price alone.",
                )
            )
        return ComputeResult(results=results, evidence=findings, warnings=warnings)


__all__ = ["DEFAULTS", "WyckoffEngine"]
