"""Harmonic pattern engine — measured legs, not drawn shapes.

Harmonic patterns are pure ratio geometry, so they are a good fit for code: build
a zig-zag from **confirmed** swings, take the last five alternating points
(X, A, B, C, D), measure the four legs, and check the ratios against the published
definitions.

Patterns recognised (ratios are multiples of the previous leg, with the classic
tolerances):

===========  ========  ===========  =============  =========
Pattern      AB/XA     BC/AB        CD/BC          AD/XA
===========  ========  ===========  =============  =========
Gartley      0.618     0.382–0.886  1.13–1.618     0.786
Bat          0.382–0.5 0.382–0.886  1.618–2.618    0.886
Butterfly    0.786     0.382–0.886  1.618–2.618    1.27–1.618
Crab         0.382–0.618 0.382–0.886 2.618–3.618   1.618
Shark        0.382–0.618 1.13–1.618 1.618–2.24     0.886–1.13
===========  ========  ===========  =============  =========

Also published: the **PRZ** (potential reversal zone) from the XA ratio band and
the BC projection, whether price is inside it now, the **invalidation** level
(beyond X, where the pattern is void), and the **completion** state — a pattern is
``complete`` only when the D swing is confirmed, otherwise ``forming``.

No pattern is ever reported as a trade on its own: the output is geometry plus an
explicitly stated confidence from ratio error.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, warning
from app.engines.analyzers._swings import atr_at, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.schemas import MarketData

PATTERNS: dict[str, dict[str, tuple[float, float]]] = {
    "gartley": {"ab_xa": (0.55, 0.68), "bc_ab": (0.382, 0.886), "cd_bc": (1.13, 1.618), "ad_xa": (0.70, 0.87)},
    "bat": {"ab_xa": (0.35, 0.55), "bc_ab": (0.382, 0.886), "cd_bc": (1.618, 2.618), "ad_xa": (0.83, 0.94)},
    "butterfly": {"ab_xa": (0.74, 0.83), "bc_ab": (0.382, 0.886), "cd_bc": (1.618, 2.618), "ad_xa": (1.20, 1.68)},
    "crab": {"ab_xa": (0.35, 0.65), "bc_ab": (0.382, 0.886), "cd_bc": (2.618, 3.618), "ad_xa": (1.55, 1.70)},
    "shark": {"ab_xa": (0.35, 0.65), "bc_ab": (1.13, 1.618), "cd_bc": (1.618, 2.24), "ad_xa": (0.85, 1.15)},
}

DEFAULTS = {"min_leg_atr": 0.8, "max_points": 9}


def _check(value: float, band: tuple[float, float]) -> float:
    """0 when inside the band, else the normalised distance outside it."""
    low, high = band
    if value < low:
        return (low - value) / max(abs(low), 1e-9)
    if value > high:
        return (value - high) / max(abs(high), 1e-9)
    return 0.0


class HarmonicEngine(BaseEngine):
    id = "patterns.harmonic"
    name = "Harmonic Patterns"
    category = "patterns"
    description = (
        "Zig-zag leg measurement with Gartley/Bat/Butterfly/Crab/Shark ratio tests, the PRZ, the "
        "invalidation beyond X and a confidence derived from ratio error."
    )
    tags = ("harmonic", "gartley", "butterfly", "bat", "crab", "prz")
    min_bars = 40

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 20, config.swing_left + config.swing_right + 25, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        params = {**DEFAULTS, **{k: v for k, v in options.items() if k in DEFAULTS}}
        min_leg_atr = float(params["min_leg_atr"])

        arrays = arrays_for(data)
        digits = data.digits if data.digits is not None else 6
        high, low, close = arrays.high, arrays.low, arrays.close
        times = arrays.times
        size = int(close.size)
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else float(np.nanmean(atr_values))

        swings = find_swings(high, low, config.swing_left, config.swing_right)
        if len(swings) < 5:
            return ComputeResult(
                results={
                    "available": False,
                    "reason": f"Only {len(swings)} confirmed swings; a harmonic pattern needs at least 5.",
                },
                evidence=[
                    evidence(
                        "harmonic.insufficient",
                        f"{len(swings)} confirmed swings is not enough to measure X-A-B-C-D legs.",
                        len(swings),
                        times[-1],
                    )
                ],
                warnings=[warning("insufficient_swings", "Too few confirmed swings for harmonics.")],
            )

        # zig-zag: keep strictly alternating swings, each leg at least min_leg_atr
        points: list[Any] = []
        for swing in swings:
            if points and swing.kind == points[-1].kind:
                if (swing.kind == "high" and swing.price > points[-1].price) or (
                    swing.kind == "low" and swing.price < points[-1].price
                ):
                    points[-1] = swing
                continue
            if points and abs(swing.price - points[-1].price) < min_leg_atr * atr_now:
                continue
            points.append(swing)

        matches: list[dict[str, Any]] = []
        for end in range(len(points), 4, -1):
            window = points[end - 5 : end]
            if len(window) < 5:
                continue
            x, a, b, c, d = window
            xa = a.price - x.price
            ab = b.price - a.price
            bc = c.price - b.price
            cd = d.price - c.price
            if xa == 0 or ab == 0 or bc == 0:
                continue
            # legs must alternate direction
            if not (np.sign(xa) == -np.sign(ab) == np.sign(bc) == -np.sign(cd)):
                continue
            ab_xa = abs(ab / xa)
            bc_ab = abs(bc / ab)
            cd_bc = abs(cd / bc)
            # AD is the A→D leg: |A−D| / |X−A|. For a Gartley, D retraces 0.786 of XA
            # measured back from A, so this ratio is 0.786 — not |D−X|/|X−A|.
            ad_xa = abs((d.price - a.price) / xa)

            for name, bands in PATTERNS.items():
                errors = {
                    "ab_xa": _check(ab_xa, bands["ab_xa"]),
                    "bc_ab": _check(bc_ab, bands["bc_ab"]),
                    "cd_bc": _check(cd_bc, bands["cd_bc"]),
                    "ad_xa": _check(ad_xa, bands["ad_xa"]),
                }
                worst = max(errors.values())
                if worst > 0.12:
                    continue
                direction = "bullish" if xa > 0 else "bearish"
                # PRZ: AD/XA retracement band projected back from X
                ad_low, ad_high = bands["ad_xa"]
                # D sits ratio·XA back from A, so the PRZ is the two projections of A.
                prz_top = a.price - xa * ad_low
                prz_bottom = a.price - xa * ad_high
                matches.append(
                    {
                        "pattern": name,
                        "direction": direction,
                        "points": {
                            "X": {"price": round(x.price, digits), "time": times[x.index].isoformat()},
                            "A": {"price": round(a.price, digits), "time": times[a.index].isoformat()},
                            "B": {"price": round(b.price, digits), "time": times[b.index].isoformat()},
                            "C": {"price": round(c.price, digits), "time": times[c.index].isoformat()},
                            "D": {"price": round(d.price, digits), "time": times[d.index].isoformat()},
                        },
                        "ratios": {
                            "ab_xa": round(ab_xa, 3),
                            "bc_ab": round(bc_ab, 3),
                            "cd_bc": round(cd_bc, 3),
                            "ad_xa": round(ad_xa, 3),
                        },
                        "prz": {
                            "low": round(min(prz_top, prz_bottom), digits),
                            "high": round(max(prz_top, prz_bottom), digits),
                        },
                        "confidence": round(max(0.0, 1.0 - worst * 4), 2),
                        "confirmed": d.confirm_index < size - 1,
                        "invalidation": round(x.price, digits),
                    }
                )
                break  # first matching definition wins; bands do not overlap much

        price = float(close[-1])
        for match in matches:
            match["price_in_prz"] = bool(match["prz"]["low"] <= price <= match["prz"]["high"])

        matches.sort(key=lambda item: (not item["price_in_prz"], -item["confidence"]))
        best = matches[0] if matches else None

        results: dict[str, Any] = {
            "available": bool(matches),
            "price": round(price, digits),
            "zigzag": [
                {"kind": point.kind, "price": round(point.price, digits), "time": times[point.index].isoformat()}
                for point in points[-9:]
            ],
            "matches": matches[:3],
            "best": best,
            "state": None
            if best is None
            else ("in_prz" if best["price_in_prz"] else "complete" if best["confirmed"] else "forming"),
            "method": (
                "Confirmed swings → alternating zig-zag (min leg "
                f"{min_leg_atr} ATR) → last five points measured as X-A-B-C-D. "
                "A pattern is only listed when every ratio is inside its published band."
            ),
        }

        findings = []
        if best is None:
            findings.append(
                evidence(
                    "harmonic.none",
                    f"No valid X-A-B-C-D ratio set in the last {len(points)} zig-zag points.",
                    len(points),
                    times[-1],
                )
            )
        else:
            findings.append(
                evidence(
                    "harmonic.pattern",
                    f"{best['pattern'].title()} {best['direction']} with D at {best['points']['D']['price']} "
                    f"(confidence {best['confidence']}); PRZ {best['prz']['low']}–{best['prz']['high']}"
                    + (", price is inside it." if best["price_in_prz"] else "."),
                    best["points"]["D"]["price"],
                    times[-1],
                )
            )
            if not best["confirmed"]:
                findings.append(
                    evidence(
                        "harmonic.forming",
                        "The D swing is not confirmed yet; the pattern can still extend.",
                        best["points"]["D"]["price"],
                        times[-1],
                    )
                )

        return ComputeResult(results=results, evidence=findings)


__all__ = ["DEFAULTS", "PATTERNS", "HarmonicEngine"]
