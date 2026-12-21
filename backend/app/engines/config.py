"""Central configuration for every deterministic engine.

Single source of truth for indicator parameters. Engines never hard-code a
period and never silently mutate the defaults: they read an ``IndicatorConfig``
instance, which is validated, immutable, serialisable and versioned, and every
engine output records the exact values used.

Baselines here are engineering defaults for broad market coverage, not claims of
optimal trading parameters.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any, Literal

CONFIG_VERSION = "1.0.0"

Kind = Literal["int", "float", "int_tuple", "str"]


class ConfigError(ValueError):
    """Raised when a parameter is unknown, mistyped or out of range."""


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """One documented, validated parameter."""

    key: str
    default: Any
    group: str
    kind: Kind
    purpose: str
    behavior: str
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "default": list(self.default) if isinstance(self.default, tuple) else self.default,
            "group": self.group,
            "kind": self.kind,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "unit": self.unit,
            "purpose": self.purpose,
            "behavior": self.behavior,
        }


def _p(
    key: str,
    default: Any,
    group: str,
    kind: Kind,
    purpose: str,
    behavior: str,
    minimum: float | None = None,
    maximum: float | None = None,
    unit: str | None = None,
) -> ParamSpec:
    return ParamSpec(key, default, group, kind, purpose, behavior, minimum, maximum, unit)


#: The parameter catalog: every key accepted by :class:`IndicatorConfig`.
CATALOG: dict[str, ParamSpec] = {
    spec.key: spec
    for spec in [
        # --- moving averages -------------------------------------------------
        _p(
            "ema_periods",
            (9, 21, 50, 200),
            "moving_averages",
            "int_tuple",
            "EMA periods published on every moving-average analysis.",
            "Each period is computed independently with an SMA seed over the first `period` closes.",
            1,
            2000,
            "bars",
        ),
        _p(
            "sma_periods",
            (20, 50, 200),
            "moving_averages",
            "int_tuple",
            "SMA periods published on every moving-average analysis.",
            "Simple arithmetic mean over the trailing window; NaN until the window is full.",
            1,
            2000,
            "bars",
        ),
        _p(
            "wma_period",
            20,
            "moving_averages",
            "int",
            "Weighted moving average period.",
            "Linear weights 1..n with the most recent close weighted n.",
            2,
            2000,
            "bars",
        ),
        _p(
            "vwma_period",
            20,
            "moving_averages",
            "int",
            "Volume-weighted moving average period.",
            "sum(close*volume)/sum(volume); NaN when the window volume is zero.",
            2,
            2000,
            "bars",
        ),
        # --- momentum --------------------------------------------------------
        _p("rsi_period", 14, "momentum", "int", "RSI lookback.", "Wilder smoothing.", 2, 500, "bars"),
        _p(
            "rsi_overbought",
            70.0,
            "momentum",
            "float",
            "RSI upper band.",
            "Above it RSI is stretched long.",
            50,
            100,
            "index",
        ),
        _p(
            "rsi_midpoint",
            50.0,
            "momentum",
            "float",
            "RSI neutral line.",
            "Cross of 50 is the momentum bias line.",
            0,
            100,
            "index",
        ),
        _p(
            "rsi_oversold",
            30.0,
            "momentum",
            "float",
            "RSI lower band.",
            "Below it RSI is stretched short.",
            0,
            50,
            "index",
        ),
        _p("macd_fast", 12, "momentum", "int", "MACD fast EMA.", "Must be smaller than macd_slow.", 2, 200, "bars"),
        _p("macd_slow", 26, "momentum", "int", "MACD slow EMA.", "Must be larger than macd_fast.", 3, 400, "bars"),
        _p("macd_signal", 9, "momentum", "int", "MACD signal EMA.", "EMA of the MACD line.", 2, 200, "bars"),
        _p(
            "stoch_k",
            14,
            "momentum",
            "int",
            "Stochastic raw %K lookback.",
            "Highest high / lowest low window.",
            2,
            200,
            "bars",
        ),
        _p("stoch_k_smooth", 3, "momentum", "int", "Stochastic %K smoothing.", "SMA applied to raw %K.", 1, 50, "bars"),
        _p("stoch_d", 3, "momentum", "int", "Stochastic %D smoothing.", "SMA applied to smoothed %K.", 1, 50, "bars"),
        _p(
            "stoch_overbought",
            80.0,
            "momentum",
            "float",
            "Stochastic upper band.",
            "Above it %K is overbought.",
            50,
            100,
            "index",
        ),
        _p(
            "stoch_oversold",
            20.0,
            "momentum",
            "float",
            "Stochastic lower band.",
            "Below it %K is oversold.",
            0,
            50,
            "index",
        ),
        _p(
            "cci_period",
            20,
            "momentum",
            "int",
            "Commodity Channel Index period.",
            "Typical price vs its mean deviation.",
            2,
            500,
            "bars",
        ),
        _p(
            "cci_overbought", 100.0, "momentum", "float", "CCI upper level.", "Classic +100 threshold.", 0, 500, "index"
        ),
        _p(
            "cci_oversold", -100.0, "momentum", "float", "CCI lower level.", "Classic -100 threshold.", -500, 0, "index"
        ),
        _p(
            "williams_period",
            14,
            "momentum",
            "int",
            "Williams %R lookback.",
            "Highest high / lowest low window.",
            2,
            500,
            "bars",
        ),
        _p(
            "williams_overbought",
            -20.0,
            "momentum",
            "float",
            "Williams %R upper level.",
            "Classic -20 threshold.",
            -100,
            0,
            "index",
        ),
        _p(
            "williams_oversold",
            -80.0,
            "momentum",
            "float",
            "Williams %R lower level.",
            "Classic -80 threshold.",
            -100,
            0,
            "index",
        ),
        _p(
            "roc_period",
            12,
            "momentum",
            "int",
            "Rate of change lookback.",
            "Percentage change over n bars.",
            1,
            500,
            "bars",
        ),
        _p("momentum_period", 10, "momentum", "int", "Momentum lookback.", "close - close[n].", 1, 500, "bars"),
        # --- volatility ------------------------------------------------------
        _p("atr_period", 14, "volatility", "int", "ATR lookback.", "Wilder smoothing of true range.", 2, 500, "bars"),
        _p("adx_period", 14, "volatility", "int", "ADX / DI lookback.", "Wilder smoothing of DX.", 2, 500, "bars"),
        _p(
            "adx_trend_threshold",
            25.0,
            "volatility",
            "float",
            "ADX trend threshold.",
            "At or above it the market is trending.",
            0,
            100,
            "index",
        ),
        _p(
            "adx_weak_threshold",
            20.0,
            "volatility",
            "float",
            "ADX weak-trend threshold.",
            "Below it the market is directionless.",
            0,
            100,
            "index",
        ),
        _p(
            "bb_period",
            20,
            "volatility",
            "int",
            "Bollinger basis period.",
            "SMA basis, population standard deviation.",
            2,
            500,
            "bars",
        ),
        _p(
            "bb_std",
            2.0,
            "volatility",
            "float",
            "Bollinger standard-deviation multiplier.",
            "Bands = basis +/- multiplier * std.",
            0.1,
            10,
            "sigma",
        ),
        _p(
            "bb_basis",
            "sma",
            "volatility",
            "str",
            "Bollinger basis type.",
            "Only `sma` is supported in this version.",
            None,
            None,
            None,
        ),
        _p(
            "hv_lookback",
            20,
            "volatility",
            "int",
            "Historical volatility window.",
            "Std of log returns, annualised by sqrt(252).",
            2,
            500,
            "bars",
        ),
        # --- trend -----------------------------------------------------------
        _p(
            "psar_init",
            0.02,
            "trend",
            "float",
            "Parabolic SAR initial acceleration.",
            "Starts at this value after each reversal.",
            0.001,
            0.5,
            "ratio",
        ),
        _p(
            "psar_step",
            0.02,
            "trend",
            "float",
            "Parabolic SAR acceleration step.",
            "Added to AF on every new extreme.",
            0.001,
            0.5,
            "ratio",
        ),
        _p(
            "psar_max",
            0.20,
            "trend",
            "float",
            "Parabolic SAR maximum acceleration.",
            "AF is capped here.",
            0.01,
            1.0,
            "ratio",
        ),
        _p(
            "donchian_period",
            20,
            "trend",
            "int",
            "Donchian channel lookback.",
            "Channel is taken over the bars before the current one, so a close can break it.",
            2,
            500,
            "bars",
        ),
        _p(
            "supertrend_period",
            10,
            "trend",
            "int",
            "Supertrend ATR lookback.",
            "ATR(period) sets the band width around the bar midpoint.",
            2,
            200,
            "bars",
        ),
        _p(
            "supertrend_multiplier",
            3.0,
            "trend",
            "float",
            "Supertrend ATR multiplier.",
            "Bands sit this many ATRs from the midpoint; larger means fewer flips.",
            0.5,
            20.0,
            "multiple",
        ),
        _p(
            "ichimoku_tenkan",
            9,
            "trend",
            "int",
            "Ichimoku Tenkan-sen period.",
            "Midpoint of the 9-bar range.",
            2,
            200,
            "bars",
        ),
        _p(
            "ichimoku_kijun",
            26,
            "trend",
            "int",
            "Ichimoku Kijun-sen period.",
            "Midpoint of the 26-bar range.",
            2,
            300,
            "bars",
        ),
        _p(
            "ichimoku_senb",
            52,
            "trend",
            "int",
            "Ichimoku Senkou Span B period.",
            "Midpoint of the 52-bar range.",
            2,
            500,
            "bars",
        ),
        _p(
            "ichimoku_displacement",
            26,
            "trend",
            "int",
            "Ichimoku cloud displacement.",
            "Cloud projected forward, Chikou shifted back.",
            1,
            300,
            "bars",
        ),
        # --- volume ----------------------------------------------------------
        _p(
            "volume_sma_period",
            20,
            "volume",
            "int",
            "Volume average period.",
            "Baseline for relative volume.",
            2,
            500,
            "bars",
        ),
        _p(
            "rel_volume_lookback",
            20,
            "volume",
            "int",
            "Relative volume lookback.",
            "Must equal or exceed the volume average period.",
            2,
            500,
            "bars",
        ),
        _p(
            "volume_spike_multiple",
            2.0,
            "volume",
            "float",
            "Volume spike multiple.",
            "Relative volume at or above it is a spike.",
            1.0,
            20,
            "x",
        ),
        _p(
            "volume_expansion_multiple",
            1.5,
            "volume",
            "float",
            "Volume expansion multiple.",
            "Relative volume at or above it is expansion.",
            1.0,
            10,
            "x",
        ),
        _p(
            "volume_contraction_multiple",
            0.7,
            "volume",
            "float",
            "Volume contraction multiple.",
            "Relative volume at or below it is contraction.",
            0.01,
            1.0,
            "x",
        ),
        # --- structure / detection ------------------------------------------
        _p(
            "swing_left",
            2,
            "structure",
            "int",
            "Left bars for a swing pivot.",
            "A pivot needs this many lower/higher bars on the left.",
            1,
            20,
            "bars",
        ),
        _p(
            "swing_right",
            2,
            "structure",
            "int",
            "Right bars for a swing pivot.",
            "A pivot is only confirmed after these bars close.",
            1,
            20,
            "bars",
        ),
        _p(
            "equal_level_tolerance_atr",
            0.10,
            "detection",
            "float",
            "Equal-highs/lows ATR tolerance.",
            "Used when no tick size is supplied.",
            0.0,
            5,
            "atr",
        ),
        _p(
            "equal_level_tolerance_ticks",
            2.0,
            "detection",
            "float",
            "Equal-highs/lows tick tolerance.",
            "Used when the instrument tick size is known.",
            0.0,
            100,
            "ticks",
        ),
        _p(
            "sr_cluster_tolerance_atr",
            0.50,
            "detection",
            "float",
            "Support/resistance clustering width.",
            "Pivots within this distance share one level.",
            0.01,
            5,
            "atr",
        ),
        _p(
            "sr_min_reactions",
            2,
            "detection",
            "int",
            "Minimum reactions for a level.",
            "Fewer reactions are dropped as noise.",
            1,
            20,
            "count",
        ),
        _p(
            "sr_max_levels",
            12,
            "detection",
            "int",
            "Maximum published S/R levels.",
            "Keeps the strongest levels only.",
            1,
            100,
            "count",
        ),
        _p(
            "zone_tolerance_atr",
            0.25,
            "detection",
            "float",
            "Zone / tolerance width.",
            "Buffer used when validating zones.",
            0.0,
            5,
            "atr",
        ),
        _p(
            "displacement_atr_multiple",
            1.20,
            "detection",
            "float",
            "Displacement candle threshold.",
            "Body at least this many ATRs.",
            0.1,
            10,
            "atr",
        ),
        _p(
            "pin_wick_ratio",
            2.0,
            "detection",
            "float",
            "Pin-bar wick/body ratio.",
            "Dominant wick must exceed body by this factor.",
            0.5,
            20,
            "ratio",
        ),
        _p(
            "strong_body_ratio",
            0.70,
            "detection",
            "float",
            "Strong candle body ratio.",
            "Body/range at or above it is strong.",
            0.3,
            1.0,
            "ratio",
        ),
        _p(
            "doji_body_ratio",
            0.10,
            "detection",
            "float",
            "Doji body ratio.",
            "Body/range at or below it is a doji.",
            0.0,
            0.5,
            "ratio",
        ),
        _p(
            "range_expansion_multiple",
            1.50,
            "detection",
            "float",
            "Range expansion multiple.",
            "Range vs ATR at or above it is expansion.",
            0.5,
            10,
            "atr",
        ),
        _p(
            "false_breakout_atr",
            0.25,
            "detection",
            "float",
            "False-breakout reclaim buffer.",
            "Close must return this far inside the level.",
            0.0,
            5,
            "atr",
        ),
        _p(
            "momentum_shift_lookback",
            5,
            "detection",
            "int",
            "Momentum shift lookback.",
            "Compares body direction over n bars.",
            1,
            50,
            "bars",
        ),
        _p(
            "breakout_lookback",
            20,
            "detection",
            "int",
            "Breakout range lookback.",
            "Close must clear the extreme of this many prior bars.",
            2,
            200,
            "bars",
        ),
        _p(
            "retest_lookback",
            10,
            "detection",
            "int",
            "Retest window.",
            "Bars allowed between a breakout and its retest.",
            1,
            100,
            "bars",
        ),
        _p(
            "ob_lookback",
            10,
            "detection",
            "int",
            "Order-block search window.",
            "How far before a displacement bar the origin candle may sit.",
            1,
            100,
            "bars",
        ),
        _p(
            "sweep_lookback",
            10,
            "detection",
            "int",
            "Liquidity sweep window.",
            "Bars allowed between a liquidity level and its sweep.",
            1,
            100,
            "bars",
        ),
        # --- regime / correlation -------------------------------------------
        _p(
            "regime_lookback",
            50,
            "regime",
            "int",
            "Regime evaluation window.",
            "ATR percentile and ADX window.",
            5,
            500,
            "bars",
        ),
        _p(
            "high_vol_percentile",
            0.80,
            "regime",
            "float",
            "High-volatility percentile.",
            "ATR percentile at or above it is high vol.",
            0.5,
            1.0,
            "quantile",
        ),
        _p(
            "low_vol_percentile",
            0.20,
            "regime",
            "float",
            "Low-volatility percentile.",
            "ATR percentile at or below it is low vol.",
            0.0,
            0.5,
            "quantile",
        ),
        _p(
            "correlation_window",
            50,
            "correlation",
            "int",
            "Rolling correlation window.",
            "Requires this many aligned observations.",
            5,
            1000,
            "bars",
        ),
        _p(
            "correlation_strong",
            0.70,
            "correlation",
            "float",
            "Strong correlation threshold.",
            "Absolute Pearson r at or above it.",
            0.1,
            1.0,
            "r",
        ),
        _p(
            "correlation_breakdown",
            0.30,
            "correlation",
            "float",
            "Correlation-breakdown threshold.",
            "Rolling r falling this far below the long-run r.",
            0.0,
            1.0,
            "r",
        ),
        _p(
            "correlation_min_samples",
            20,
            "correlation",
            "int",
            "Minimum correlation samples.",
            "Below it the result is insufficient_data.",
            3,
            1000,
            "count",
        ),
    ]
}


@dataclass(frozen=True, slots=True)
class IndicatorConfig:
    """Immutable, validated indicator configuration."""

    # moving averages
    ema_periods: tuple[int, ...] = (9, 21, 50, 200)
    sma_periods: tuple[int, ...] = (20, 50, 200)
    wma_period: int = 20
    vwma_period: int = 20
    # momentum
    rsi_period: int = 14
    rsi_overbought: float = 70.0
    rsi_midpoint: float = 50.0
    rsi_oversold: float = 30.0
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    stoch_k: int = 14
    stoch_k_smooth: int = 3
    stoch_d: int = 3
    stoch_overbought: float = 80.0
    stoch_oversold: float = 20.0
    cci_period: int = 20
    cci_overbought: float = 100.0
    cci_oversold: float = -100.0
    williams_period: int = 14
    williams_overbought: float = -20.0
    williams_oversold: float = -80.0
    roc_period: int = 12
    momentum_period: int = 10
    # volatility
    atr_period: int = 14
    adx_period: int = 14
    adx_trend_threshold: float = 25.0
    adx_weak_threshold: float = 20.0
    bb_period: int = 20
    bb_std: float = 2.0
    bb_basis: str = "sma"
    hv_lookback: int = 20
    # trend
    psar_init: float = 0.02
    psar_step: float = 0.02
    psar_max: float = 0.20
    donchian_period: int = 20
    supertrend_period: int = 10
    supertrend_multiplier: float = 3.0
    ichimoku_tenkan: int = 9
    ichimoku_kijun: int = 26
    ichimoku_senb: int = 52
    ichimoku_displacement: int = 26
    # volume
    volume_sma_period: int = 20
    rel_volume_lookback: int = 20
    volume_spike_multiple: float = 2.0
    volume_expansion_multiple: float = 1.5
    volume_contraction_multiple: float = 0.7
    # structure / detection
    swing_left: int = 2
    swing_right: int = 2
    equal_level_tolerance_atr: float = 0.10
    equal_level_tolerance_ticks: float = 2.0
    sr_cluster_tolerance_atr: float = 0.50
    sr_min_reactions: int = 2
    sr_max_levels: int = 12
    zone_tolerance_atr: float = 0.25
    displacement_atr_multiple: float = 1.20
    pin_wick_ratio: float = 2.0
    strong_body_ratio: float = 0.70
    doji_body_ratio: float = 0.10
    range_expansion_multiple: float = 1.50
    false_breakout_atr: float = 0.25
    momentum_shift_lookback: int = 5
    breakout_lookback: int = 20
    retest_lookback: int = 10
    ob_lookback: int = 10
    sweep_lookback: int = 10
    # regime / correlation
    regime_lookback: int = 50
    high_vol_percentile: float = 0.80
    low_vol_percentile: float = 0.20
    correlation_window: int = 50
    correlation_strong: float = 0.70
    correlation_breakdown: float = 0.30
    correlation_min_samples: int = 20

    # ------------------------------------------------------------------ api
    def to_dict(self) -> dict[str, Any]:
        """Serialisable form, with a version stamp."""
        values: dict[str, Any] = {}
        for field in fields(self):
            value = getattr(self, field.name)
            values[field.name] = list(value) if isinstance(value, tuple) else value
        return {"version": CONFIG_VERSION, "values": values}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> IndicatorConfig:
        values = payload.get("values", payload)
        unknown = sorted(set(values) - set(CATALOG))
        if unknown:
            raise ConfigError(f"unknown parameter(s): {', '.join(unknown)}")
        normalized = {k: tuple(v) if CATALOG[k].kind == "int_tuple" else v for k, v in values.items()}
        config = cls(**normalized)  # type: ignore[arg-type]
        config.validate()
        return config

    def with_overrides(self, overrides: Mapping[str, Any] | None) -> IndicatorConfig:
        """Return a validated copy; the global defaults are never mutated."""
        if not overrides:
            return self
        unknown = sorted(set(overrides) - set(CATALOG))
        if unknown:
            raise ConfigError(f"unknown parameter(s): {', '.join(unknown)}")
        changed = dict(overrides)
        if "ema_periods" in changed:
            changed["ema_periods"] = tuple(changed["ema_periods"])
        if "sma_periods" in changed:
            changed["sma_periods"] = tuple(changed["sma_periods"])
        config = replace(self, **changed)
        config.validate()
        return config

    def validate(self) -> None:
        """Validate types, ranges and cross-field rules."""
        for field in fields(self):
            spec = CATALOG[field.name]
            value = getattr(self, field.name)
            if spec.kind == "int_tuple":
                if not isinstance(value, (tuple, list)) or not value:
                    raise ConfigError(f"{field.name} must be a non-empty list of periods")
                for item in value:
                    if isinstance(item, bool) or not isinstance(item, int):
                        raise ConfigError(f"{field.name} must contain integers only")
                    if not spec.minimum <= item <= spec.maximum:  # type: ignore[operator]
                        raise ConfigError(f"{field.name}={item} outside [{spec.minimum}, {spec.maximum}]")
                continue
            if spec.kind == "int":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ConfigError(f"{field.name} must be an integer")
            elif spec.kind == "float":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ConfigError(f"{field.name} must be a number")
                value = float(value)
            elif spec.kind == "str" and not isinstance(value, str):
                raise ConfigError(f"{field.name} must be a string")
            if spec.minimum is not None and float(value) < spec.minimum:
                raise ConfigError(f"{field.name}={value} below minimum {spec.minimum}")
            if spec.maximum is not None and float(value) > spec.maximum:
                raise ConfigError(f"{field.name}={value} above maximum {spec.maximum}")

        if self.macd_fast >= self.macd_slow:
            raise ConfigError("macd_fast must be smaller than macd_slow")
        if not self.rsi_oversold < self.rsi_midpoint < self.rsi_overbought:
            raise ConfigError("RSI levels must satisfy oversold < midpoint < overbought")
        if self.stoch_oversold >= self.stoch_overbought:
            raise ConfigError("stoch_oversold must be smaller than stoch_overbought")
        if self.cci_oversold >= self.cci_overbought:
            raise ConfigError("cci_oversold must be smaller than cci_overbought")
        if self.williams_oversold >= self.williams_overbought:
            raise ConfigError("williams_oversold must be smaller than williams_overbought")
        if self.bb_basis != "sma":
            raise ConfigError("bb_basis supports only 'sma' in this version")
        if self.psar_init > self.psar_max or self.psar_step > self.psar_max:
            raise ConfigError("Parabolic SAR acceleration values must not exceed psar_max")
        if self.supertrend_multiplier <= 0:
            raise ConfigError("supertrend_multiplier must be positive")
        if self.ichimoku_tenkan >= self.ichimoku_kijun:
            raise ConfigError("ichimoku_tenkan must be smaller than ichimoku_kijun")
        if self.ichimoku_senb <= self.ichimoku_kijun:
            raise ConfigError("ichimoku_senb must be larger than ichimoku_kijun")
        if self.rel_volume_lookback < self.volume_sma_period:
            raise ConfigError("rel_volume_lookback must be >= volume_sma_period")
        if self.volume_contraction_multiple >= self.volume_expansion_multiple:
            raise ConfigError("volume_contraction_multiple must be smaller than volume_expansion_multiple")
        if self.low_vol_percentile >= self.high_vol_percentile:
            raise ConfigError("low_vol_percentile must be smaller than high_vol_percentile")
        if self.adx_weak_threshold >= self.adx_trend_threshold:
            raise ConfigError("adx_weak_threshold must be smaller than adx_trend_threshold")
        if self.correlation_min_samples > self.correlation_window:
            raise ConfigError("correlation_min_samples must not exceed correlation_window")
        if self.doji_body_ratio >= self.strong_body_ratio:
            raise ConfigError("doji_body_ratio must be smaller than strong_body_ratio")

    @property
    def fingerprint(self) -> str:
        """Stable hash of the resolved values, recorded with every output."""
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def periods_snapshot(self) -> dict[str, Any]:
        """The values an analysis card needs, without the full catalog."""
        return self.to_dict()["values"]


DEFAULT_CONFIG = IndicatorConfig()
DEFAULT_CONFIG.validate()


def catalog() -> list[dict[str, Any]]:
    """The parameter catalog as plain dictionaries (for docs and the API)."""
    return [spec.as_dict() for spec in CATALOG.values()]


def describe() -> dict[str, Any]:
    return {"version": CONFIG_VERSION, "parameters": catalog(), "defaults": DEFAULT_CONFIG.to_dict()["values"]}
