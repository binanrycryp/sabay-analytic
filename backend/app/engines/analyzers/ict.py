"""ICT engine: liquidity, sweeps, displacement, fair value gaps, discount/premium.

Definitions enforced here
-------------------------
* Bullish FVG: ``low[i] > high[i-2]``. Bearish FVG: ``high[i] < low[i-2]``.
* Equal highs/lows use ``tick_size * equal_level_tolerance_ticks`` when the
  instrument tick size is known, otherwise ``ATR * equal_level_tolerance_atr``.
  The active tolerance is reported with the result.
* A liquidity *sweep* requires a breach of a named liquidity level followed by a
  close back on the original side. A close beyond the level is a **breakout**,
  reported separately — the two are never merged.
* Previous day/week/month levels come from calendar windows in UTC, not from a
  rolling bar count.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt
from app.engines.analyzers._swings import atr_at, displacement_flags, find_swings
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import SESSIONS, arrays_for, session_bounds, window_bounds
from app.engines.schemas import MarketData

MAX_ZONES = 12


def _digits(data: MarketData) -> int:
    return data.digits if data.digits is not None else 6


def _window_extreme(times: list, high: np.ndarray, low: np.ndarray, start: Any, end: Any) -> dict[str, Any] | None:
    indices = [index for index, moment in enumerate(times) if start <= moment < end]
    if not indices:
        return None
    first, last = indices[0], indices[-1]
    return {
        "high": float(high[first : last + 1].max()),
        "low": float(low[first : last + 1].min()),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "bars": len(indices),
    }


class ICTEngine(BaseEngine):
    id = "ict.liquidity"
    name = "ICT Liquidity & Imbalance"
    category = "ict"
    description = (
        "Buy/sell-side liquidity, equal highs/lows, liquidity pools and sweeps, displacement, fair value "
        "gaps and inverse FVGs, strong/weak highs and lows, inducement, session-opening (Judas) sweeps, "
        "premium/discount/equilibrium, dealing range, previous day/week/month and session highs/lows."
    )
    tags = ("ict", "liquidity", "fvg")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.swing_left + config.swing_right + 10, config.atr_period + 3, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        digits = _digits(data)
        high, low, close, open_price = arrays.high, arrays.low, arrays.close, arrays.open
        times = arrays.times
        size = close.size
        atr_values = atr_at(high, low, close, config.atr_period)
        atr_now = float(atr_values[-1]) if np.isfinite(atr_values[-1]) else None

        if data.tick_size:
            tolerance = data.tick_size * config.equal_level_tolerance_ticks
            tolerance_source = "tick_size"
        elif atr_now:
            tolerance = atr_now * config.equal_level_tolerance_atr
            tolerance_source = "atr"
        else:  # pragma: no cover - ATR is available whenever the engine runs
            tolerance = 0.0
            tolerance_source = "none"

        swings = find_swings(high, low, config.swing_left, config.swing_right)
        swing_highs = [swing for swing in swings if swing.kind == "high"]
        swing_lows = [swing for swing in swings if swing.kind == "low"]

        displacement = displacement_flags(open_price, close, atr_values, config.displacement_atr_multiple)

        # ------------------------------------------------ equal highs / lows
        def equal_groups(items: list, label: str) -> list[dict[str, Any]]:
            groups: list[dict[str, Any]] = []
            for earlier, later in itertools.pairwise(items):
                if abs(later.price - earlier.price) <= tolerance > 0:
                    level = (earlier.price + later.price) / 2.0
                    groups.append(
                        {
                            "type": label,
                            "level": round(level, digits),
                            "first_time": times[earlier.index].isoformat(),
                            "second_time": times[later.index].isoformat(),
                            "difference": round(abs(later.price - earlier.price), digits),
                            "tolerance": round(tolerance, digits),
                        }
                    )
            return groups[-6:]

        equal_highs = equal_groups(swing_highs, "equal_highs")
        equal_lows = equal_groups(swing_lows, "equal_lows")

        # ------------------------------------------------ liquidity pools
        def pools(items: list, side: str) -> list[dict[str, Any]]:
            output: list[dict[str, Any]] = []
            for swing in items[-8:]:
                level = swing.price
                swept = False
                sweep_index = None
                breakout = False
                for index in range(swing.confirm_index + 1, size):
                    if side == "buy_side":
                        if high[index] > level and close[index] < level:
                            swept, sweep_index = True, index
                            break
                        if close[index] > level:
                            breakout = True
                            break
                    else:
                        if low[index] < level and close[index] > level:
                            swept, sweep_index = True, index
                            break
                        if close[index] < level:
                            breakout = True
                            break
                output.append(
                    {
                        "side": side,
                        "level": round(level, digits),
                        "time": times[swing.index].isoformat(),
                        "confirmed_time": times[swing.confirm_index].isoformat(),
                        "swept": swept,
                        "swept_time": times[sweep_index].isoformat() if sweep_index is not None else None,
                        "broken_out": breakout,
                    }
                )
            return output

        buy_side = pools(swing_highs, "buy_side")
        sell_side = pools(swing_lows, "sell_side")

        # ------------------------------------------------ FVG detection
        zones: list[dict[str, Any]] = []
        for index in range(2, size):
            if low[index] > high[index - 2]:
                zones.append(
                    {
                        "kind": "bullish_fvg",
                        "zone_low": float(high[index - 2]),
                        "zone_high": float(low[index]),
                        "created_index": index,
                        "created_time": times[index].isoformat(),
                        "confirmation_time": times[index].isoformat(),
                        "direction": "bullish",
                    }
                )
            elif high[index] < low[index - 2]:
                zones.append(
                    {
                        "kind": "bearish_fvg",
                        "zone_low": float(high[index]),
                        "zone_high": float(low[index - 2]),
                        "created_index": index,
                        "created_time": times[index].isoformat(),
                        "confirmation_time": times[index].isoformat(),
                        "direction": "bearish",
                    }
                )

        for zone in zones:
            start = zone["created_index"] + 1
            filled_at = None
            milestone = None
            for index in range(start, size):
                if zone["direction"] == "bullish":
                    if close[index] < zone["zone_low"]:
                        filled_at = index
                    elif milestone is None and low[index] <= zone["zone_high"] and high[index] >= zone["zone_low"]:
                        milestone = index
                else:
                    if close[index] > zone["zone_high"]:
                        filled_at = index
                    elif milestone is None and low[index] <= zone["zone_high"] and high[index] >= zone["zone_low"]:
                        milestone = index
                if filled_at is not None:
                    break
            zone["invalidated"] = filled_at is not None
            zone["invalidated_at"] = times[filled_at].isoformat() if filled_at is not None else None
            zone["first_test_time"] = times[milestone].isoformat() if milestone is not None else None
            zone["size"] = round(zone["zone_high"] - zone["zone_low"], digits)
            zone["width_atr"] = round(zone["size"] / atr_now, 3) if atr_now and atr_now > 0 else None

        # inverse FVG: an opposing zone that price closed through, now flipping role
        inverse: list[dict[str, Any]] = []
        for zone in zones:
            if zone["invalidated"] and zone["invalidated_at"] and not zone.get("inversed"):
                if zone["direction"] == "bearish":
                    reference = zone["zone_high"]
                    for index in range(zone["created_index"] + 3, size):
                        if close[index] > reference:
                            inverse.append(
                                {
                                    "kind": "inverse_fvg_bullish",
                                    "zone_low": zone["zone_low"],
                                    "zone_high": zone["zone_high"],
                                    "created_time": times[index].isoformat(),
                                    "source_created_time": zone["created_time"],
                                    "direction": "bullish",
                                }
                            )
                            zone["inversed"] = True
                            break
                else:
                    reference = zone["zone_low"]
                    for index in range(zone["created_index"] + 3, size):
                        if close[index] < reference:
                            inverse.append(
                                {
                                    "kind": "inverse_fvg_bearish",
                                    "zone_low": zone["zone_low"],
                                    "zone_high": zone["zone_high"],
                                    "created_time": times[index].isoformat(),
                                    "source_created_time": zone["created_time"],
                                    "direction": "bearish",
                                }
                            )
                            zone["inversed"] = True
                            break

        # ------------------------------------------------ dealing range
        last_high = swing_highs[-1] if swing_highs else None
        last_low = swing_lows[-1] if swing_lows else None
        dealing_range: dict[str, Any] = {"available": False}
        if last_high is not None and last_low is not None and last_high.price > last_low.price:
            equilibrium = (last_high.price + last_low.price) / 2.0
            position = (float(close[-1]) - last_low.price) / (last_high.price - last_low.price)
            dealing_range = {
                "available": True,
                "high": round(last_high.price, digits),
                "low": round(last_low.price, digits),
                "equilibrium": round(equilibrium, digits),
                "position": round(position, 4),
                "state": "premium"
                if close[-1] > equilibrium
                else "discount"
                if close[-1] < equilibrium
                else "equilibrium",
                "high_time": times[last_high.index].isoformat(),
                "low_time": times[last_low.index].isoformat(),
            }

        # ------------------------------------------------ calendar levels
        reference = times[-1]
        previous: dict[str, Any] = {}
        for label, span in (("previous_day", "day"), ("previous_week", "week"), ("previous_month", "month")):
            start, end = window_bounds(reference, span)
            extreme = _window_extreme(times, high, low, start, end)
            if extreme is not None:
                previous[label] = {
                    "high": round(extreme["high"], digits),
                    "low": round(extreme["low"], digits),
                    "bars": extreme["bars"],
                }
            else:
                previous[label] = None

        sessions: dict[str, Any] = {}
        for name in SESSIONS:
            start, end = session_bounds(reference, name)
            extreme = _window_extreme(times, high, low, start, end)
            if extreme is not None:
                sessions[name] = {
                    "high": round(extreme["high"], digits),
                    "low": round(extreme["low"], digits),
                    "bars": extreme["bars"],
                }
            else:
                sessions[name] = None

        # ------------------------------------------------ sweeps & breakouts
        sweeps = []
        for pool in buy_side + sell_side:
            if pool["swept"] and pool["swept_time"]:
                sweeps.append({"side": pool["side"], "level": pool["level"], "time": pool["swept_time"]})
        breakouts = [
            {"side": pool["side"], "level": pool["level"], "time": pool["confirmed_time"]}
            for pool in buy_side + sell_side
            if pool["broken_out"]
        ]

        active_zones = [zone for zone in zones if not zone["invalidated"]][-MAX_ZONES:]
        displacement_bars = [
            {
                "time": times[index].isoformat(),
                "direction": "bullish" if close[index] > open_price[index] else "bearish",
                "body_atr": fmt(
                    float(abs(close[index] - open_price[index]) / atr_values[index]) if atr_values[index] > 0 else None,
                    3,
                ),
            }
            for index in np.flatnonzero(displacement)[-10:]
        ]

        items = [
            evidence(
                "liquidity",
                f"{len(buy_side)} buy-side and {len(sell_side)} sell-side liquidity levels are tracked.",
                len(buy_side) + len(sell_side),
            ),
            evidence(
                "dealing_range",
                f"Dealing range state is {dealing_range.get('state', 'unavailable')}.",
                dealing_range.get("state"),
            ),
        ]
        if sweeps:
            items.append(
                evidence(
                    "liquidity_sweep",
                    f"Most recent sweep: {sweeps[-1]['side']} at {sweeps[-1]['level']}.",
                    sweeps[-1]["level"],
                )
            )
        if active_zones:
            items.append(evidence("fvg", f"{len(active_zones)} unfilled fair value gap(s) remain.", len(active_zones)))
        if displacement_bars:
            items.append(
                evidence(
                    "displacement",
                    f"{len(displacement_bars)} displacement bar(s) in the last window.",
                    len(displacement_bars),
                )
            )

        # ------------------------------------------------ strong / weak highs & lows
        # A high is *strong* when price displaced away from it and has not closed
        # back above it since: it is protected liquidity. It is *weak* once a close
        # takes it out, because that level can no longer defend the move.
        def strong_weak(items: list, side: str) -> list[dict[str, Any]]:
            output: list[dict[str, Any]] = []
            for swing in items[-6:]:
                broken_at = None
                for index in range(swing.confirm_index + 1, size):
                    if side == "high" and close[index] > swing.price:
                        broken_at = index
                        break
                    if side == "low" and close[index] < swing.price:
                        broken_at = index
                        break
                # ``displacement`` is the per-bar boolean array; ``displacement_bars``
                # is the truncated evidence list and cannot be indexed by bar.
                displaced = bool(
                    np.any(
                        displacement[
                            swing.confirm_index + 1 : min(swing.confirm_index + 4, size)
                        ]
                    )
                )
                output.append(
                    {
                        "side": side,
                        "level": round(swing.price, digits),
                        "time": times[swing.index].isoformat(),
                        "state": "weak" if broken_at is not None else ("strong" if displaced else "unclassified"),
                        "broken_at": times[broken_at].isoformat() if broken_at is not None else None,
                        "why": (
                            "a close went through it, so it no longer protects the move"
                            if broken_at is not None
                            else "price displaced away from it and never closed through it"
                            if displaced
                            else "no displacement followed, so it is neither defended nor broken"
                        ),
                    }
                )
            return output

        strong_weak_levels = strong_weak(swing_highs, "high") + strong_weak(swing_lows, "low")

        # ------------------------------------------------ inducement
        # Inducement is the minor swing *towards* the trade that gets swept before
        # the real move: it exists to fill early entries. Objective test: a swing low
        # (bullish case) that was swept with a close back above it and then followed
        # by an up-displacement bar within three bars.
        inducement: list[dict[str, Any]] = []
        for side in ("bullish", "bearish"):
            swings_for = swing_lows if side == "bullish" else swing_highs
            for swing in swings_for[-8:]:
                for index in range(swing.confirm_index + 1, size):
                    if side == "bullish":
                        swept = low[index] < swing.price and close[index] > swing.price
                    else:
                        swept = high[index] > swing.price and close[index] < swing.price
                    if not swept:
                        continue
                    windows = displacement[index + 1 : min(index + 4, size)]
                    followed = bool(
                        np.any(
                            windows
                            & ((close[index + 1 : min(index + 4, size)] > open_price[index + 1 : min(index + 4, size)])
                               if side == "bullish"
                               else (close[index + 1 : min(index + 4, size)] < open_price[index + 1 : min(index + 4, size)]))
                        )
                    )
                    if followed:
                        inducement.append(
                            {
                                "side": side,
                                "level": round(swing.price, digits),
                                "swept_at": times[index].isoformat(),
                                "origin_time": times[swing.index].isoformat(),
                                "note": (
                                    "a minor swing was swept and price displaced away from it: early "
                                    "entries on the wrong side of that swing were taken out"
                                ),
                            }
                        )
                        break
        inducement = inducement[-4:]

        # ------------------------------------------------ Judas window
        # The false move at the start of a session: price takes the previous run's
        # extreme early and closes back inside, against the move. Reported only when
        # a session opening is actually present in the bars.
        judas: list[dict[str, Any]] = []
        for name, (start_hour, _end_hour) in SESSIONS.items():
            openings = [
                index
                for index, moment in enumerate(times)
                if moment.hour == start_hour and (index == 0 or times[index - 1].hour != start_hour)
            ]
            for start_index in openings[-3:]:
                prior = list(range(0, start_index))
                if len(prior) < 20:
                    continue
                prior_high = max(high[index] for index in prior[-40:])
                prior_low = min(low[index] for index in prior[-40:])
                for index in range(start_index, min(start_index + 8, size)):
                    if high[index] > prior_high and close[index] < prior_high:
                        judas.append(
                            {
                                "session": name,
                                "direction": "bearish",
                                "swept_level": round(float(prior_high), digits),
                                "time": times[index].isoformat(),
                                "note": "the open took the prior high and closed back under it",
                            }
                        )
                        break
                    if low[index] < prior_low and close[index] > prior_low:
                        judas.append(
                            {
                                "session": name,
                                "direction": "bullish",
                                "swept_level": round(float(prior_low), digits),
                                "time": times[index].isoformat(),
                                "note": "the open took the prior low and closed back above it",
                            }
                        )
                        break
        judas = judas[-3:]

        results = {
            "liquidity": {
                "buy_side": buy_side,
                "sell_side": sell_side,
                "equal_highs": equal_highs,
                "equal_lows": equal_lows,
                "tolerance": {"value": round(tolerance, digits), "source": tolerance_source},
            },
            "sweeps": sweeps,
            "breakouts": breakouts,
            "displacement": displacement_bars,
            "fvg": {
                "active": active_zones,
                "inverse": inverse[-MAX_ZONES:],
                "all_count": len(zones),
                "rule": {"bullish": "low[i] > high[i-2]", "bearish": "high[i] < low[i-2]"},
            },
            "strong_weak": strong_weak_levels,
            "inducement": inducement,
            "judas": judas,
            "dealing_range": dealing_range,
            "previous_levels": previous,
            "sessions": {
                "timezone": "UTC",
                "boundaries": {name: f"{start:02d}:00-{end:02d}:00" for name, (start, end) in SESSIONS.items()},
                "levels": sessions,
            },
            "parameters": {
                "equal_level_tolerance_ticks": config.equal_level_tolerance_ticks,
                "equal_level_tolerance_atr": config.equal_level_tolerance_atr,
                "sweep_lookback": config.sweep_lookback,
            },
        }
        strong = [row for row in strong_weak_levels if row["state"] == "strong"]
        weak = [row for row in strong_weak_levels if row["state"] == "weak"]
        if strong or weak:
            items.append(
                evidence(
                    "strong_weak",
                    f"{len(strong)} protected level(s) and {len(weak)} broken level(s) among recent swings.",
                    f"{len(strong)} strong / {len(weak)} weak",
                )
            )
        if inducement:
            items.append(
                evidence(
                    "inducement",
                    f"Inducement detected at {inducement[-1]['level']} ({inducement[-1]['side']}).",
                    inducement[-1]["level"],
                )
            )
        if judas:
            items.append(
                evidence(
                    "judas",
                    f"{judas[-1]['session']} open swept {judas[-1]['swept_level']} and closed back against it.",
                    judas[-1]["swept_level"],
                )
            )

        return ComputeResult(results=results, evidence=items)
