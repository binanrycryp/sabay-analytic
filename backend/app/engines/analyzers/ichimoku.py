"""Ichimoku engine — the full TK/Kumo decision layer.

`technical.trend` publishes the Ichimoku *values* (and price versus the cloud).
This engine publishes the Ichimoku *strategy*, which is a different thing: the
crosses, the cloud's own direction and thickness, and how the five lines agree.

* **TK cross** — Tenkan (9) crossing Kijun (26). The bar, direction and whether
  the cross happened above or below the cloud are all published, because a cross
  inside the cloud is widely treated as noise.
* **Kumo twist** — Senkou A crossing Senkou B (the cloud changing colour). This
  is dated on the bar where the twist is *plotted*, which is ``displacement``
  bars after the spans were computed, and the projection is labelled separately.
* **Cloud thickness** — ``|SenkouA − SenkouB| / ATR14``: a thin cloud flips
  easily, a thick one is real support/resistance.
* **Chikou check** — the lagging line against price ``displacement`` bars ago.
* **Agreement score** — 0–4 from TK, price vs cloud, cloud colour and Chikou. The
  verdict is only published when at least three agree.

All projection values are marked ``projected`` and never mixed into the historical
line so a consumer cannot confuse "the cloud ahead" with "the cloud now".
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, index_time, warning
from app.engines.analyzers._swings import atr_at
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators.trend import ichimoku
from app.engines.schemas import MarketData


class IchimokuEngine(BaseEngine):
    id = "ichimoku.cloud"
    name = "Ichimoku Strategy"
    category = "ichimoku"
    description = (
        "Tenkan/Kijun cross with cloud context, Kumo twist, cloud thickness in ATR, Chikou check and a "
        "five-part agreement score. Projection is labelled separately from the plotted cloud."
    )
    tags = ("ichimoku", "kumo", "tk_cross", "chikou")
    min_bars = 60

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(
            config.ichimoku_senb + config.ichimoku_displacement + 10,
            config.atr_period + 20,
            60,
        )

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close = arrays.high, arrays.low, arrays.close
        times = arrays.times
        size = int(close.size)
        displacement = config.ichimoku_displacement

        cloud = ichimoku(
            high,
            low,
            close,
            config.ichimoku_tenkan,
            config.ichimoku_kijun,
            config.ichimoku_senb,
            displacement,
        )
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))

        def last(array: np.ndarray) -> float | None:
            value = array[-1] if array.size else np.nan
            return float(value) if np.isfinite(value) else None

        tenkan, kijun = last(cloud["tenkan"]), last(cloud["kijun"])
        span_a, span_b = last(cloud["senkou_a"]), last(cloud["senkou_b"])
        if None in (tenkan, kijun) or span_a is None or span_b is None:
            raise ValueError("Ichimoku lines unavailable for this window")

        price = float(close[-1])
        cloud_top, cloud_bottom = max(span_a, span_b), min(span_a, span_b)
        position = "above_cloud" if price > cloud_top else ("below_cloud" if price < cloud_bottom else "inside_cloud")
        thickness_atr = (cloud_top - cloud_bottom) / atr_now if atr_now else None

        # --- TK cross ------------------------------------------------------
        tk_cross: dict[str, Any] | None = None
        for index in range(max(1, size - 20), size):
            prev_tenkan, prev_kijun = cloud["tenkan"][index - 1], cloud["kijun"][index - 1]
            now_tenkan, now_kijun = cloud["tenkan"][index], cloud["kijun"][index]
            if not all(np.isfinite(v) for v in (prev_tenkan, prev_kijun, now_tenkan, now_kijun)):
                continue
            diff_prev, diff_now = prev_tenkan - prev_kijun, now_tenkan - now_kijun
            if diff_prev == 0 or diff_now == 0 or np.sign(diff_prev) == np.sign(diff_now):
                continue
            at_index = max(0, index - displacement)
            a_then, b_then = cloud["senkou_a"][at_index], cloud["senkou_b"][at_index]
            where = "unknown"
            if np.isfinite(a_then) and np.isfinite(b_then):
                top_then, bottom_then = max(a_then, b_then), min(a_then, b_then)
                where = (
                    "above_cloud"
                    if close[index] > top_then
                    else "below_cloud"
                    if close[index] < bottom_then
                    else "inside_cloud"
                )
            tk_cross = {
                "side": "bullish" if diff_now > 0 else "bearish",
                "index": index,
                "time": index_time(times, index),
                "price": fmt(close[index], digits),
                "in_cloud": where == "inside_cloud",
                "cloud_context": where,
                "bars_ago": size - 1 - index,
            }

        # --- Kumo twist ----------------------------------------------------
        twist: dict[str, Any] | None = None
        for index in range(max(1, size - 30), size):
            prev_a, prev_b = cloud["senkou_a"][index - 1], cloud["senkou_b"][index - 1]
            now_a, now_b = cloud["senkou_a"][index], cloud["senkou_b"][index]
            if not all(np.isfinite(v) for v in (prev_a, prev_b, now_a, now_b)):
                continue
            if np.sign(prev_a - prev_b) != np.sign(now_a - now_b):
                twist = {
                    "index": index,
                    "time": index_time(times, index),
                    "bars_ago": size - 1 - index,
                    "new_colour": "bullish" if now_a > now_b else "bearish",
                    "note": "Plotted bar; the spans were computed displacement bars earlier.",
                }

        # --- Chikou --------------------------------------------------------
        chikou_below = price < float(close[-1 - displacement]) if size > displacement else None
        chikou_state = None if chikou_below is None else ("above" if not chikou_below else "below")

        # --- future projection --------------------------------------------
        future_a = [float(v) for v in cloud["senkou_a_future"] if np.isfinite(v)]
        future_b = [float(v) for v in cloud["senkou_b_future"] if np.isfinite(v)]
        future_colour = None
        if future_a and future_b:
            future_colour = "bullish" if future_a[-1] > future_b[-1] else "bearish"

        # --- agreement -----------------------------------------------------
        checks = {
            "tk": None if tk_cross is None else tk_cross["side"],
            "price_vs_cloud": (
                "bullish" if position == "above_cloud" else ("bearish" if position == "below_cloud" else None)
            ),
            "cloud_colour": "bullish" if span_a > span_b else "bearish",
            "chikou": None if chikou_state is None else ("bullish" if chikou_state == "above" else "bearish"),
        }
        bull = sum(1 for value in checks.values() if value == "bullish")
        bear = sum(1 for value in checks.values() if value == "bearish")
        agreement = max(bull, bear)
        verdict = "neutral"
        if agreement >= 3 and bull > bear:
            verdict = "bullish"
        elif agreement >= 3 and bear > bull:
            verdict = "bearish"
        if tk_cross is not None and tk_cross["in_cloud"] and verdict != "neutral":
            verdict = "weak_" + verdict

        results: dict[str, Any] = {
            "price": fmt(price, digits),
            "lines": {
                "tenkan": fmt(tenkan, digits),
                "kijun": fmt(kijun, digits),
                "senkou_a": fmt(span_a, digits),
                "senkou_b": fmt(span_b, digits),
                "tk_spread_atr": (
                    round((tenkan - kijun) / atr_now, 3)
                    if atr_now and tenkan is not None and kijun is not None
                    else None
                ),
            },
            "cloud": {
                "top": fmt(cloud_top, digits),
                "bottom": fmt(cloud_bottom, digits),
                "colour": "bullish" if span_a > span_b else "bearish",
                "thickness_atr": round(thickness_atr, 3) if thickness_atr is not None else None,
                "thickness_state": None
                if thickness_atr is None
                else "thick" if thickness_atr >= 0.5 else "thin",
                "position": position,
            },
            "tk_cross": tk_cross,
            "kumo_twist": twist,
            "chikou": {
                "state": chikou_state,
                "reference_close": fmt(float(close[-1 - displacement]), digits) if size > displacement else None,
            },
            "projection": {
                "senkou_a": [fmt(v, digits) for v in future_a],
                "senkou_b": [fmt(v, digits) for v in future_b],
                "colour": future_colour,
                "labelled": "projected",
            },
            "agreement": {"score": agreement, "max": 4, "checks": checks, "verdict": verdict},
            "parameters": {
                "tenkan": config.ichimoku_tenkan,
                "kijun": config.ichimoku_kijun,
                "senkou_b": config.ichimoku_senb,
                "displacement": displacement,
            },
        }

        findings = []
        if tk_cross is not None:
            findings.append(
                evidence(
                    "ichimoku.tk_cross",
                    f"{tk_cross['side']} TK cross {tk_cross['bars_ago']} bars ago at {tk_cross['price']}, "
                    f"{tk_cross['cloud_context'].replace('_', ' ')}"
                    + (" (inside the cloud: weaker)." if tk_cross["in_cloud"] else "."),
                    tk_cross["price"],
                    times[-1],
                )
            )
        findings.append(
            evidence(
                "ichimoku.cloud",
                f"Price {results['price']} is {position.replace('_', ' ')} "
                f"({results['cloud']['bottom']}–{results['cloud']['top']}), "
                f"cloud {results['cloud']['colour']} and {results['cloud']['thickness_state']}.",
                results["cloud"]["top"],
                times[-1],
            )
        )
        if twist is not None:
            findings.append(
                evidence(
                    "ichimoku.twist",
                    f"Kumo twist {twist['bars_ago']} bars ago; the cloud is now {twist['new_colour']}.",
                    twist["new_colour"],
                    times[-1],
                )
            )
        findings.append(
            evidence(
                "ichimoku.agreement",
                f"{agreement}/4 Ichimoku checks agree → {verdict.replace('_', ' ')}.",
                agreement,
                times[-1],
            )
        )

        warnings = []
        if thickness_atr is not None and thickness_atr < 0.1:
            warnings.append(
                warning("thin_cloud", "The cloud is very thin: support and resistance are unreliable here.")
            )
        return ComputeResult(results=results, evidence=findings, warnings=warnings)


__all__ = ["IchimokuEngine"]
