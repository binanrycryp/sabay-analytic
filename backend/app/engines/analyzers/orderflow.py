"""Order-flow pressure engine — what OHLCV can honestly say about buying/selling.

This engine does **not** have a bid/ask tape, so it must not pretend to publish a
real delta. What it publishes are documented *proxies*, each with the formula in
its name so nobody can mistake them for exchange order flow:

* **Bar delta proxy** — close location value scaled by volume:
  ``volume × (2·(close − low)/(high − low) − 1)``. A bar that closes on its high
  is treated as buying-dominated, on its low as selling-dominated.
* **CVD proxy** — the running sum of that per-bar value over the window.
* **Imbalance** — ``|Σdelta| / Σvolume`` over the last N bars: how one-sided the
  window is, in ``[0, 1]``.
* **Absorption** — a high-volume, small-range bar whose delta fights the move:
  effort without result, i.e. someone is taking the other side.
* **Effort vs result** — volume z-score against range z-score. High volume with
  a small range is absorption; low volume with a big range is a thin move that
  should not be trusted.
* **Delta divergence** — price makes a higher high while the CVD proxy makes a
  lower high (or the mirror), over confirmed swings.

Every number is derived from the same validated candles the chart shows; no
external feed is consulted.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, index_time, warning
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

DEFAULTS = {"window": 20, "absorption_range_atr": 0.6, "absorption_volume_z": 1.0, "divergence_bars": 2}


class OrderFlowEngine(BaseEngine):
    id = "orderflow.pressure"
    name = "Order Flow Pressure"
    category = "orderflow"
    description = (
        "Volume-weighted bar delta and CVD proxies, imbalance, absorption, effort-vs-result and "
        "delta divergence. Proxies from OHLCV, explicitly not exchange order flow."
    )
    tags = ("orderflow", "delta", "cvd", "absorption", "imbalance")
    min_bars = 60

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 25, config.swing_left + config.swing_right + 30, 60)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        window = max(5, int(params["window"]))

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close, open_price, volume = arrays.high, arrays.low, arrays.close, arrays.open, arrays.volume
        times = arrays.times
        size = int(close.size)
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))
        if not np.isfinite(atr_now) or atr_now <= 0:
            raise ValueError("ATR unavailable; cannot normalise pressure")

        if not np.any(volume > 0):
            return ComputeResult(
                results={
                    "available": False,
                    "reason": "This feed reports no volume, so buying/selling pressure cannot be inferred.",
                },
                evidence=[
                    evidence(
                        "orderflow.unavailable",
                        "No volume in the feed: a delta proxy would be invented, so none is published.",
                        None,
                        times[-1],
                    )
                ],
                warnings=[warning("no_volume", "Volume is zero for every bar in this window.")],
            )

        ranges = np.maximum(high - low, np.finfo(float).eps)
        clv = np.clip((2.0 * (close - low) / ranges - 1.0), -1.0, 1.0)  # close location value
        bar_delta = clv * volume
        cvd = np.cumsum(bar_delta)

        tail = slice(max(0, size - window), size)
        window_delta = float(np.sum(bar_delta[tail]))
        window_volume = float(np.sum(volume[tail]))
        imbalance = abs(window_delta) / window_volume if window_volume > 0 else 0.0
        pressure = "buying" if window_delta > 0 else ("selling" if window_delta < 0 else "balanced")

        volume_mean = float(np.mean(volume[tail]))
        volume_std = float(np.std(volume[tail])) or 1.0
        range_mean = float(np.mean(high[tail] - low[tail]))
        range_std = float(np.std(high[tail] - low[tail])) or 1.0

        absorptions: list[dict[str, Any]] = []
        for index in range(max(0, size - window), size):
            bar_range = float(high[index] - low[index])
            z_volume = (float(volume[index]) - volume_mean) / volume_std
            small_range = bar_range <= float(params["absorption_range_atr"]) * atr_now
            if z_volume >= float(params["absorption_volume_z"]) and small_range:
                against = (bar_delta[index] > 0 and close[index] < open_price[index]) or (
                    bar_delta[index] < 0 and close[index] > open_price[index]
                )
                absorptions.append(
                    {
                        "index": index,
                        "time": index_time(times, index),
                        "volume_z": round(z_volume, 2),
                        "range_atr": round(bar_range / atr_now, 2),
                        "delta_proxy": round(float(bar_delta[index]), 2),
                        "against_the_candle": bool(against),
                        "level": fmt(close[index], digits),
                    }
                )

        # effort vs result on the latest bar
        z_volume_now = (float(volume[-1]) - volume_mean) / volume_std
        z_range_now = (float(high[-1] - low[-1]) - range_mean) / range_std
        if z_volume_now >= 1 and z_range_now <= 0.2:
            effort = "high_effort_low_result"
        elif z_volume_now <= -0.5 and z_range_now >= 1:
            effort = "low_effort_wide_move"
        else:
            effort = "balanced"

        # delta divergence against confirmed swings
        swings = find_swings(high, low, config.swing_left, config.swing_right)
        divergences: list[dict[str, Any]] = []
        recent = [s for s in swings if s.confirm_index <= size - 1][-6:]
        for first, second in itertools.pairwise(recent):
            if first.kind != second.kind:
                continue
            if second.confirm_index - first.confirm_index < 3:
                continue
            if second.kind == "high" and second.price > first.price and cvd[second.index] < cvd[first.index]:
                divergences.append(
                    {
                        "side": "bearish",
                        "kind": "higher_high_lower_cvd",
                        "price_first": fmt(first.price, digits),
                        "price_second": fmt(second.price, digits),
                        "time": index_time(times, second.index),
                    }
                )
            if second.kind == "low" and second.price < first.price and cvd[second.index] > cvd[first.index]:
                divergences.append(
                    {
                        "side": "bullish",
                        "kind": "lower_low_higher_cvd",
                        "price_first": fmt(first.price, digits),
                        "price_second": fmt(second.price, digits),
                        "time": index_time(times, second.index),
                    }
                )

        last_cvd = float(cvd[-1])
        cvd_slope = float(cvd[-1] - cvd[max(0, size - window)])
        results: dict[str, Any] = {
            "available": True,
            "method": "OHLCV proxies: close-location-value × volume; no bid/ask tape is available.",
            "parameters": {"window": window, "absorption_range_atr": params["absorption_range_atr"]},
            "last_bar": {
                "delta_proxy": round(float(bar_delta[-1]), 2),
                "volume": fmt(float(volume[-1]), 2),
                "close_location": round(float(clv[-1]), 3),
                "range_atr": round(float(high[-1] - low[-1]) / atr_now, 2),
            },
            "window": {
                "bars": window,
                "delta": round(window_delta, 2),
                "volume": fmt(window_volume, 2),
                "imbalance": round(imbalance, 3),
                "pressure": pressure,
                "cvd_slope": round(cvd_slope, 2),
            },
            "cvd": {
                "value": round(last_cvd, 2),
                "direction": "rising" if cvd_slope > 0 else ("falling" if cvd_slope < 0 else "flat"),
            },
            "absorption": absorptions[-3:],
            "effort_vs_result": {
                "state": effort,
                "volume_z": round(z_volume_now, 2),
                "range_z": round(z_range_now, 2),
            },
            "divergence": divergences[-2:],
        }

        findings = [
            evidence(
                "orderflow.pressure",
                f"{window}-bar delta proxy is {round(window_delta, 2)} ({pressure}), imbalance {round(imbalance, 3)}.",
                round(imbalance, 3),
                times[-1],
            )
        ]
        if absorptions:
            last = absorptions[-1]
            findings.append(
                evidence(
                    "orderflow.absorption",
                    f"Volume z {last['volume_z']} with a {last['range_atr']} ATR range at {last['level']}"
                    + (" — delta fought the candle." if last["against_the_candle"] else "."),
                    last["level"],
                    times[-1],
                )
            )
        if divergences:
            last = divergences[-1]
            findings.append(
                evidence(
                    "orderflow.divergence",
                    f"{last['side']} delta divergence: {last['kind']} at {last['price_second']}.",
                    last["price_second"],
                    times[-1],
                )
            )
        return ComputeResult(results=results, evidence=findings)


__all__ = ["DEFAULTS", "OrderFlowEngine"]
