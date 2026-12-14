"""Multi-timeframe analysis.

Higher timeframes are built by aggregating the base series on real UTC bucket
boundaries, so every HTF bar is a complete bucket and timestamps align exactly.
Incomplete buckets are dropped, never forward-filled.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, warning
from app.engines.analyzers._swings import find_swings, sequence_labels, trend_from_labels
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.errors import InvalidInputError
from app.engines.indicators import momentum as momentum_ind
from app.engines.indicators import moving_averages as ma_ind
from app.engines.schemas import TIMEFRAMES, Candle, MarketData


def aggregate_candles(candles: list[Candle], base_minutes: int, target_minutes: int) -> tuple[list[Candle], int]:
    """Aggregate into complete buckets. Returns ``(candles, dropped_partial)``."""
    if target_minutes <= base_minutes or target_minutes % base_minutes != 0:
        raise InvalidInputError(
            f"timeframe aggregation requires {target_minutes} to be a multiple of {base_minutes} and larger than it"
        )
    buckets: dict[int, list[Candle]] = {}
    for candle in candles:
        epoch_minutes = int(candle.open_time.timestamp() // 60)
        bucket = epoch_minutes - epoch_minutes % target_minutes
        buckets.setdefault(bucket, []).append(candle)

    output: list[Candle] = []
    dropped = 0
    step = timedelta(minutes=base_minutes)
    for start, group in sorted(buckets.items()):
        start_time = datetime.fromtimestamp(start * 60, tz=UTC)
        end_time = start_time + timedelta(minutes=target_minutes)
        if group[-1].open_time + step < end_time:
            dropped += 1
            continue
        output.append(
            Candle(
                open_time=start_time,
                open=group[0].open,
                high=max(candle.high for candle in group),
                low=min(candle.low for candle in group),
                close=group[-1].close,
                volume=float(sum(candle.volume for candle in group)),
                complete=True,
            )
        )
    return output, dropped


def _timeframe_state(data: MarketData, config: IndicatorConfig) -> dict[str, Any]:
    arrays = arrays_for(data)
    close = arrays.close
    if close.size < 3:
        return {"timeframe": data.timeframe, "bars": int(close.size), "trend": "unavailable"}

    fast = ma_ind.moving_average_set(close, arrays.volume, (20, 50), (20,), 20, 20)["ema"]
    ema20 = float(fast[20][-1]) if np.isfinite(fast[20][-1]) else None
    ema50 = float(fast[50][-1]) if np.isfinite(fast[50][-1]) else None
    adx_block = momentum_ind.adx_from(arrays.high, arrays.low, close, config.adx_period)
    adx_now = float(adx_block["adx"][-1]) if np.isfinite(adx_block["adx"][-1]) else None
    plus_di = float(adx_block["plus_di"][-1]) if np.isfinite(adx_block["plus_di"][-1]) else None
    minus_di = float(adx_block["minus_di"][-1]) if np.isfinite(adx_block["minus_di"][-1]) else None

    swings = find_swings(arrays.high, arrays.low, config.swing_left, config.swing_right)
    labels = sequence_labels(swings)
    structure = trend_from_labels(labels) if labels else "undetermined"

    alignment = "mixed"
    if ema20 is not None and ema50 is not None:
        if close[-1] > ema20 > ema50:
            alignment = "bullish"
        elif close[-1] < ema20 < ema50:
            alignment = "bearish"
        else:
            alignment = "mixed"

    directional = {"bullish": 0, "bearish": 0}
    if alignment in directional:
        directional[alignment] += 1
    if structure.startswith("bullish"):
        directional["bullish"] += 1
    elif structure.startswith("bearish"):
        directional["bearish"] += 1
    if adx_now is not None and adx_now >= config.adx_trend_threshold and plus_di is not None and minus_di is not None:
        if plus_di > minus_di:
            directional["bullish"] += 1
        elif minus_di > plus_di:
            directional["bearish"] += 1

    trend = "mixed"
    if directional["bullish"] >= 2 and directional["bearish"] == 0:
        trend = "bullish"
    elif directional["bearish"] >= 2 and directional["bullish"] == 0:
        trend = "bearish"

    return {
        "timeframe": data.timeframe,
        "bars": int(close.size),
        "last_close": round(float(close[-1]), 6),
        "ema20": round(ema20, 6) if ema20 else None,
        "ema50": round(ema50, 6) if ema50 else None,
        "ema_alignment": alignment,
        "adx": round(adx_now, 3) if adx_now is not None else None,
        "structure": structure,
        "trend": trend,
        "votes": directional,
        "last_swing_high": (round(swings[-1].price, 6) if swings and swings[-1].kind == "high" else None),
        "last_swing_low": (round(swings[-1].price, 6) if swings and swings[-1].kind == "low" else None),
        "label_sequence": [label["label"] for label in labels[-6:]],
    }


class MultiTimeframeEngine(BaseEngine):
    id = "mtf.multi_timeframe"
    name = "Multi-Timeframe Analysis"
    category = "mtf"
    description = (
        "Aggregates or aligns higher timeframes on UTC bucket boundaries, compares trend, structure and "
        "momentum, reports confluence and flags timeframe conflicts."
    )
    tags = ("mtf", "confluence", "alignment")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.swing_left + config.swing_right + 10, config.atr_period + 3, 40)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        base_minutes = TIMEFRAMES[data.timeframe]
        requested = options.get("aggregate") or ["1h", "4h"]
        if not isinstance(requested, list):
            raise InvalidInputError("options.aggregate must be a list of timeframe ids")

        warnings = []
        series: dict[str, MarketData] = {data.timeframe: data}
        dropped: dict[str, int] = {}
        for timeframe in requested:
            if timeframe not in TIMEFRAMES:
                raise InvalidInputError(f"unsupported timeframe: {timeframe}")
            if TIMEFRAMES[timeframe] <= base_minutes:
                warnings.append(
                    warning(
                        "skipped_timeframe",
                        f"{timeframe} is not higher than {data.timeframe}; skipped.",
                        {"timeframe": timeframe},
                    )
                )
                continue
            candles, partial = aggregate_candles(data.completed, base_minutes, TIMEFRAMES[timeframe])
            dropped[timeframe] = partial
            series[timeframe] = data.model_copy(
                update={"timeframe": timeframe, "candles": candles, "provider": f"{data.provider}:aggregated"}
            )

        states = {timeframe: _timeframe_state(series[timeframe], config) for timeframe in series}
        base_state = states[data.timeframe]
        higher = {
            timeframe: state
            for timeframe, state in states.items()
            if timeframe != data.timeframe and state["trend"] != "unavailable"
        }

        conflicts = [
            {
                "higher_timeframe": timeframe,
                "lower_timeframe": data.timeframe,
                "higher_trend": state["trend"],
                "lower_trend": base_state["trend"],
            }
            for timeframe, state in higher.items()
            if {state["trend"], base_state["trend"]} == {"bullish", "bearish"}
        ]

        directional = [state["trend"] for state in higher.values() if state["trend"] in ("bullish", "bearish")]
        if base_state["trend"] in ("bullish", "bearish"):
            directional.append(base_state["trend"])
        if not directional:
            confluence = "no_directional_confluence"
        elif len(set(directional)) == 1:
            confluence = f"{directional[0]}_confluence"
        else:
            confluence = "conflict"

        alignment_notes: list[str] = []
        for timeframe, state in higher.items():
            alignment_notes.append(
                f"{timeframe}: {state['trend']} (EMA {state['ema_alignment']}, "
                f"structure {state['structure']}, ADX {state['adx']})"
            )

        items = [
            evidence(
                "confluence",
                f"Confluence across {', '.join(states)} is {confluence}.",
                confluence,
            )
        ]
        for timeframe, state in higher.items():
            items.append(
                evidence(
                    "higher_timeframe_trend",
                    f"{timeframe} trend is {state['trend']} with structure {state['structure']}.",
                    state["trend"],
                )
            )
        if conflicts:
            items.append(
                evidence("timeframe_conflict", f"{len(conflicts)} timeframe conflict(s) detected.", len(conflicts))
            )

        results = {
            "timeframes": states,
            "confluence": confluence,
            "conflicts": conflicts,
            "higher_timeframes": list(higher),
            "alignment_notes": alignment_notes,
            "alignment": {
                "method": "UTC bucket aggregation",
                "dropped_partial_buckets": dropped,
                "unfilled_candles": False,
            },
            "parameters": {"swing_left": config.swing_left, "swing_right": config.swing_right},
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)


class CorrelationEngine(BaseEngine):
    id = "correlation.cross_asset"
    name = "Cross-Asset Correlation"
    category = "correlation"
    description = (
        "Pearson correlation on timestamp-aligned closes, rolling correlation, strength labelling and "
        "correlation-breakdown detection. Correlation is not causation."
    )
    tags = ("correlation", "cross_asset")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return config.correlation_min_samples

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        from app.engines.data import align_series, pearson

        other_payload = options.get("other")
        if not other_payload:
            raise InvalidInputError(
                "options.other must contain a second series {symbol, asset_class, timeframe, candles}"
            )
        other = MarketData.model_validate(other_payload)
        if other.timeframe != data.timeframe:
            raise InvalidInputError(
                f"timeframes differ: {other.timeframe} vs {data.timeframe}; align the data before correlating"
            )

        left, right, common = align_series(data, other)
        if left.size < config.correlation_min_samples:
            from app.engines.errors import InsufficientDataError

            raise InsufficientDataError(
                "Not enough timestamp-aligned observations to correlate.",
                required=config.correlation_min_samples,
                available=int(left.size),
            )

        full = pearson(left, right)
        window = min(config.correlation_window, int(left.size))
        latest = pearson(left[-window:], right[-window:])

        rolling_values: list[dict[str, Any]] = []
        for end in range(window, left.size + 1):
            value = pearson(left[end - window : end], right[end - window : end])
            if value is None:
                continue
            rolling_values.append({"time": common[end - 1].isoformat(), "r": round(value, 4)})

        strong = None
        if latest is not None:
            magnitude = abs(latest)
            strong = "strong" if magnitude >= config.correlation_strong else "moderate" if magnitude >= 0.4 else "weak"

        breakdown = False
        if full is not None and latest is not None:
            breakdown = abs(full - latest) >= config.correlation_breakdown

        warnings = []
        if data.volume_kind != other.volume_kind:
            warnings.append(
                warning(
                    "volume_kind_mismatch",
                    "The two series do not share the same volume kind; only closes were compared.",
                )
            )

        items = [
            evidence(
                "correlation",
                f"Pearson r between {data.symbol} and {other.symbol} is "
                f"{round(latest, 4) if latest is not None else None} over {window} "
                f"aligned observations ({strong or 'unavailable'}).",
                latest,
            )
        ]
        if breakdown:
            items.append(
                evidence(
                    "correlation_breakdown", "The rolling correlation has moved away from its long-run value.", True
                )
            )

        results = {
            "symbol": data.symbol,
            "other_symbol": other.symbol,
            "observations": int(left.size),
            "window": window,
            "pearson": round(full, 4) if full is not None else None,
            "rolling_latest": round(latest, 4) if latest is not None else None,
            "strength": strong,
            "direction": None if latest is None else "positive" if latest > 0 else "negative" if latest < 0 else "none",
            "breakdown": breakdown,
            "rolling": rolling_values[-30:],
            "thresholds": {
                "window": config.correlation_window,
                "strong": config.correlation_strong,
                "breakdown": config.correlation_breakdown,
                "min_samples": config.correlation_min_samples,
            },
            "disclaimer": "Correlation describes co-movement in the sample; it does not imply causation or stability.",
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)
