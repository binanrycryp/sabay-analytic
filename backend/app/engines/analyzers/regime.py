"""Market regime engine: trend / range and volatility classification.

Every classification is a deterministic threshold on a published indicator, and
the thresholds travel with the result. A regime describes the recent past; it is
not a forecast and must never be presented as one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, warning
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators import momentum as momentum_ind
from app.engines.indicators import moving_averages as ma_ind
from app.engines.indicators import volatility as vol_ind
from app.engines.indicators import volume as volume_ind
from app.engines.schemas import MarketData


def _as_float(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


DISCLAIMER = (
    "Regime labels describe the recent window only. They are not a forecast and carry no directional guarantee."
)


class RegimeEngine(BaseEngine):
    id = "regime.market_regime"
    name = "Market Regime"
    category = "regime"
    description = (
        "Trend/range classification from ADX and DI, volatility regime from the ATR percentile, "
        "and volume participation."
    )
    tags = ("regime", "volatility", "trend")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.adx_period * 2 + 5, config.regime_lookback + 5, config.atr_period + 3)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        adx_block = momentum_ind.adx_from(arrays.high, arrays.low, arrays.close, config.adx_period)
        atr_values = vol_ind.atr(arrays.high, arrays.low, arrays.close, config.atr_period)
        volatility = vol_ind.volatility_state(
            atr_values, config.regime_lookback, config.high_vol_percentile, config.low_vol_percentile
        )
        relative = volume_ind.relative_volume(arrays.volume, config.volume_sma_period)
        ema_set = ma_ind.moving_average_set(
            arrays.close, arrays.volume, (20, 50), (20,), config.wma_period, config.vwma_period
        )

        adx_now = float(adx_block["adx"][-1]) if np.isfinite(adx_block["adx"][-1]) else None
        plus_di = float(adx_block["plus_di"][-1]) if np.isfinite(adx_block["plus_di"][-1]) else None
        minus_di = float(adx_block["minus_di"][-1]) if np.isfinite(adx_block["minus_di"][-1]) else None
        ema20 = float(ema_set["ema"][20][-1]) if np.isfinite(ema_set["ema"][20][-1]) else None
        ema50 = float(ema_set["ema"][50][-1]) if np.isfinite(ema_set["ema"][50][-1]) else None
        close = float(arrays.close[-1])

        trend_regime = "unknown"
        direction = "neutral"
        if adx_now is not None:
            if adx_now >= config.adx_trend_threshold:
                trend_regime = "trending"
                if plus_di is not None and minus_di is not None:
                    direction = "bullish" if plus_di > minus_di else "bearish" if minus_di > plus_di else "neutral"
            elif adx_now < config.adx_weak_threshold:
                trend_regime = "ranging"
            else:
                trend_regime = "transitional"

        alignment = "unknown"
        if ema20 is not None and ema50 is not None:
            if close > ema20 > ema50:
                alignment = "bullish_alignment"
            elif close < ema20 < ema50:
                alignment = "bearish_alignment"
            else:
                alignment = "mixed"

        relative_now = float(relative[-1]) if np.isfinite(relative[-1]) else None
        if relative_now is None:
            volume_regime = "unknown"
        elif relative_now >= config.volume_spike_multiple:
            volume_regime = "spike"
        elif relative_now >= config.volume_expansion_multiple:
            volume_regime = "expanding"
        elif relative_now <= config.volume_contraction_multiple:
            volume_regime = "contracting"
        else:
            volume_regime = "normal"

        warnings = []
        if config.regime_lookback > arrays.close.size:
            warnings.append(
                warning(
                    "short_window",
                    "The series is shorter than the regime lookback; percentile ranks use the available bars.",
                    {"requested": config.regime_lookback, "available": int(arrays.close.size)},
                )
            )

        items = [
            evidence(
                "trend_regime",
                f"ADX({config.adx_period}) is {fmt(adx_now)}: regime is {trend_regime}"
                + (f" ({direction})" if trend_regime == "trending" else "")
                + ".",
                trend_regime,
            ),
            evidence(
                "volatility_regime",
                f"ATR percentile is {fmt(_as_float(volatility['atr_percentile']), 3)}: {volatility['state']}.",
                volatility["state"],
            ),
        ]

        results = {
            "trend": {
                "regime": trend_regime,
                "direction": direction,
                "adx": fmt(adx_now),
                "plus_di": fmt(plus_di),
                "minus_di": fmt(minus_di),
                "ema_alignment": alignment,
                "ema20": fmt(ema20),
                "ema50": fmt(ema50),
            },
            "volatility": {
                "state": volatility["state"],
                "atr": fmt(_as_float(volatility["atr"])),
                "atr_percentile": fmt(_as_float(volatility["atr_percentile"]), 4),
                "high_percentile": config.high_vol_percentile,
                "low_percentile": config.low_vol_percentile,
            },
            "volume": {
                "regime": volume_regime,
                "relative_volume": fmt(relative_now, 3),
                "volume_kind": data.volume_kind,
            },
            "thresholds": {
                "adx_trend": config.adx_trend_threshold,
                "adx_weak": config.adx_weak_threshold,
                "regime_lookback": config.regime_lookback,
                "volume_spike_multiple": config.volume_spike_multiple,
                "volume_expansion_multiple": config.volume_expansion_multiple,
                "volume_contraction_multiple": config.volume_contraction_multiple,
            },
            "disclaimer": DISCLAIMER,
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)
