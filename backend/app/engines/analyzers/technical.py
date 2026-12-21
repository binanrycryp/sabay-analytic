"""Technical indicator engines.

These engines publish numbers only. No engine in this module produces a trading
signal, a direction recommendation or a score.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from app.engines.analyzers._common import evidence, fmt, last_value, series_points, warning
from app.engines.base import BaseEngine, ComputeResult
from app.engines.config import IndicatorConfig
from app.engines.data import arrays_for
from app.engines.indicators import momentum as momentum_ind
from app.engines.indicators import moving_averages as ma_ind
from app.engines.indicators import trend as trend_ind
from app.engines.indicators import volatility as vol_ind
from app.engines.indicators import volume as volume_ind
from app.engines.schemas import MarketData


class MovingAverageEngine(BaseEngine):
    id = "technical.moving_averages"
    name = "Moving Averages"
    category = "technical"
    description = "EMA 9/21/50/200, SMA 20/50/200, WMA(20) and VWMA(20) with the EMA stack classification."
    tags = ("trend", "averages")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(max(config.ema_periods), max(config.sma_periods), config.wma_period, config.vwma_period)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        averages = ma_ind.moving_average_set(
            arrays.close,
            arrays.volume,
            config.ema_periods,
            config.sma_periods,
            config.wma_period,
            config.vwma_period,
        )
        summary = ma_ind.describe_stack(arrays.close, averages)
        warnings = []
        unavailable: list[str] = []
        series: dict[str, list[dict[str, Any]]] = {}
        for family, periods in averages.items():
            for period, values in periods.items():
                latest = last_value(values)
                if latest is None:
                    unavailable.append(f"{family}_{period}")
                series[f"{family}_{period}"] = series_points(arrays.times, values, 30)
                if latest is not None:
                    summary["levels"][f"{family}_{period}"] = fmt(latest)

        if "vwma" in series and last_value(arrays.volume[-config.vwma_period :]) is not None:
            window_volume = float(np.nansum(arrays.volume[-config.vwma_period :]))
            if window_volume <= 0:
                warnings.append(warning("zero_volume", "VWMA is unavailable: the lookback volume sums to zero."))

        close = float(arrays.close[-1])
        items = []
        ema200 = last_value(averages["ema"].get(200, np.array([]))) if 200 in averages["ema"] else None
        if ema200 is not None:
            relation = "above" if close > ema200 else "below" if close < ema200 else "at"
            items.append(
                evidence(
                    "price_vs_ema200", f"Close {close} is {relation} the 200-period EMA ({fmt(ema200)}).", fmt(ema200)
                )
            )
        ema50 = last_value(averages["ema"].get(50, np.array([])))
        if ema50 is not None:
            relation = "above" if close > ema50 else "below" if close < ema50 else "at"
            items.append(
                evidence("price_vs_ema50", f"Close {close} is {relation} the 50-period EMA ({fmt(ema50)}).", fmt(ema50))
            )

        results = {
            "last_close": fmt(close),
            "levels": summary["levels"],
            "ema_stack": summary["ema_stack"],
            "averages_above_price": summary["averages_above_price"],
            "averages_below_price": summary["averages_below_price"],
            "unavailable": unavailable,
            "series": series,
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)


class MomentumEngine(BaseEngine):
    id = "technical.momentum"
    name = "Momentum Indicators"
    category = "technical"
    description = "RSI(14), MACD(12,26,9), Stochastic(14,3,3), CCI(20), Williams %R(14), ROC(12) and Momentum(10)."
    tags = ("momentum", "oscillators")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(
            config.rsi_period + 1,
            config.macd_slow + config.macd_signal,
            config.stoch_k + config.stoch_k_smooth + config.stoch_d,
            config.cci_period,
            config.williams_period,
            config.roc_period + 1,
            config.momentum_period + 1,
        )

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        rsi_values = momentum_ind.rsi(arrays.close, config.rsi_period)
        macd_line, signal_line, histogram = momentum_ind.macd(
            arrays.close, config.macd_fast, config.macd_slow, config.macd_signal
        )
        raw_k, smooth_k, percent_d = momentum_ind.stochastic(
            arrays.high, arrays.low, arrays.close, config.stoch_k, config.stoch_k_smooth, config.stoch_d
        )
        cci_values = momentum_ind.cci(arrays.high, arrays.low, arrays.close, config.cci_period)
        williams = momentum_ind.williams_r(arrays.high, arrays.low, arrays.close, config.williams_period)
        roc_values = momentum_ind.roc(arrays.close, config.roc_period)
        momentum_values = momentum_ind.momentum(arrays.close, config.momentum_period)

        rsi_now = last_value(rsi_values)
        macd_now = last_value(macd_line)
        hist_now = last_value(histogram)
        stoch_now = last_value(smooth_k)
        cci_now = last_value(cci_values)
        williams_now = last_value(williams)
        roc_now = last_value(roc_values)

        items = []
        if rsi_now is not None:
            state = momentum_ind.rsi_state(rsi_now, config.rsi_overbought, config.rsi_oversold, config.rsi_midpoint)
            items.append(evidence("rsi", f"RSI({config.rsi_period}) is {fmt(rsi_now)} ({state}).", fmt(rsi_now)))
        if macd_now is not None and hist_now is not None:
            side = "above" if hist_now > 0 else "below" if hist_now < 0 else "on"
            items.append(evidence("macd", f"MACD histogram is {side} zero ({fmt(hist_now)}).", fmt(hist_now)))
        if roc_now is not None:
            items.append(
                evidence("roc", f"Rate of change over {config.roc_period} bars is {fmt(roc_now)}%.", fmt(roc_now))
            )

        results = {
            "rsi": {
                "period": config.rsi_period,
                "value": fmt(rsi_now),
                "state": momentum_ind.rsi_state(
                    rsi_now, config.rsi_overbought, config.rsi_oversold, config.rsi_midpoint
                ),
                "overbought": config.rsi_overbought,
                "oversold": config.rsi_oversold,
                "series": series_points(arrays.times, rsi_values, 40),
            },
            "macd": {
                "fast": config.macd_fast,
                "slow": config.macd_slow,
                "signal_period": config.macd_signal,
                "macd": fmt(macd_now),
                "signal": fmt(last_value(signal_line)),
                "histogram": fmt(hist_now),
                "bias": None
                if hist_now is None
                else ("bullish" if hist_now > 0 else "bearish" if hist_now < 0 else "neutral"),
                "series": series_points(arrays.times, macd_line, 40),
                "signal_series": series_points(arrays.times, signal_line, 40),
            },
            "stochastic": {
                "k_period": config.stoch_k,
                "k": fmt(last_value(raw_k)),
                "k_smoothed": fmt(stoch_now),
                "d": fmt(last_value(percent_d)),
                "overbought": config.stoch_overbought,
                "oversold": config.stoch_oversold,
                "state": None
                if stoch_now is None
                else "overbought"
                if stoch_now >= config.stoch_overbought
                else "oversold"
                if stoch_now <= config.stoch_oversold
                else "mid",
            },
            "cci": {
                "period": config.cci_period,
                "value": fmt(cci_now),
                "overbought": config.cci_overbought,
                "oversold": config.cci_oversold,
                "state": None
                if cci_now is None
                else "overbought"
                if cci_now >= config.cci_overbought
                else "oversold"
                if cci_now <= config.cci_oversold
                else "mid",
            },
            "williams_r": {
                "period": config.williams_period,
                "value": fmt(williams_now),
                "overbought": config.williams_overbought,
                "oversold": config.williams_oversold,
            },
            "roc": {
                "period": config.roc_period,
                "value": fmt(roc_now),
                "series": series_points(arrays.times, roc_values, 40),
            },
            "momentum": {"period": config.momentum_period, "value": fmt(last_value(momentum_values))},
        }
        return ComputeResult(results=results, evidence=items)


class VolatilityEngine(BaseEngine):
    id = "technical.volatility"
    name = "Volatility Indicators"
    category = "technical"
    description = "ATR(14) with Wilder smoothing, Bollinger Bands(20,2) and annualised historical volatility(20)."
    tags = ("volatility", "atr", "bollinger")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(config.atr_period + 1, config.bb_period, config.hv_lookback + 2)

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        tr = vol_ind.true_range(arrays.high, arrays.low, arrays.close)
        atr_values = vol_ind.atr(arrays.high, arrays.low, arrays.close, config.atr_period)
        upper, basis, lower, width, percent_b = vol_ind.bollinger(arrays.close, config.bb_period, config.bb_std)
        hv_values = vol_ind.historical_volatility(arrays.close, config.hv_lookback)
        atr_now = last_value(atr_values)
        close = float(arrays.close[-1])
        items = []
        if atr_now is not None:
            items.append(
                evidence(
                    "atr",
                    f"ATR({config.atr_period}) is {fmt(atr_now)} ({fmt(100 * atr_now / close, 3)}% of price).",
                    fmt(atr_now),
                )
            )
        b_upper = last_value(upper)
        b_lower = last_value(lower)
        if b_upper is not None and b_lower is not None:
            position = "above" if close > b_upper else "below" if close < b_lower else "inside"
            items.append(
                evidence(
                    "bollinger_position",
                    f"Close {fmt(close)} is {position} the Bollinger Bands ({fmt(b_lower)} – {fmt(b_upper)}).",
                    fmt(last_value(percent_b)),
                )
            )
        results = {
            "true_range": {"value": fmt(last_value(tr)), "series": series_points(arrays.times, tr, 30)},
            "atr": {
                "period": config.atr_period,
                "value": fmt(atr_now),
                "percent_of_price": fmt(100 * atr_now / close, 3) if atr_now else None,
                "series": series_points(arrays.times, atr_values, 40),
            },
            "bollinger": {
                "period": config.bb_period,
                "multiplier": config.bb_std,
                "basis_type": config.bb_basis,
                "std_convention": "population",
                "upper": fmt(b_upper),
                "basis": fmt(last_value(basis)),
                "lower": fmt(b_lower),
                "width": fmt(last_value(width)),
                "percent_b": fmt(last_value(percent_b)),
            },
            "historical_volatility": {
                "lookback": config.hv_lookback,
                "annualisation": 252,
                "value_percent": fmt(last_value(hv_values), 3),
                "series": series_points(arrays.times, hv_values, 30),
            },
        }
        return ComputeResult(results=results, evidence=items)


class TrendEngine(BaseEngine):
    id = "technical.trend"
    name = "Trend Indicators"
    category = "technical"
    description = (
        "ADX(14) with +DI/-DI, Parabolic SAR(0.02/0.02/0.20), Ichimoku(9,26,52,26), "
        "a Donchian(20) channel over the bars before the current one, and "
        "Supertrend(10, 3xATR) with its last flip bar. No look-ahead."
    )
    tags = ("trend", "adx", "ichimoku", "psar", "donchian", "supertrend")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return max(
            config.adx_period * 2 + 1,
            3,
            config.ichimoku_senb + config.ichimoku_displacement,
            config.donchian_period + 1,
            config.supertrend_period + 2,
        )

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        adx_block = momentum_ind.adx_from(arrays.high, arrays.low, arrays.close, config.adx_period)
        sar_values, sar_trend = trend_ind.psar(
            arrays.high, arrays.low, arrays.close, config.psar_init, config.psar_step, config.psar_max
        )
        channel = trend_ind.donchian(arrays.high, arrays.low, config.donchian_period)
        atr_series = vol_ind.atr(arrays.high, arrays.low, arrays.close, config.supertrend_period)
        st_line, st_direction = trend_ind.supertrend(
            arrays.high, arrays.low, arrays.close, atr_series, config.supertrend_multiplier
        )
        cloud = trend_ind.ichimoku(
            arrays.high,
            arrays.low,
            arrays.close,
            config.ichimoku_tenkan,
            config.ichimoku_kijun,
            config.ichimoku_senb,
            config.ichimoku_displacement,
        )
        adx_now = last_value(adx_block["adx"])
        plus_di = last_value(adx_block["plus_di"])
        minus_di = last_value(adx_block["minus_di"])
        close = float(arrays.close[-1])
        items = []
        if adx_now is not None:
            if adx_now >= config.adx_trend_threshold:
                strength = "trending"
            elif adx_now < config.adx_weak_threshold:
                strength = "directionless"
            else:
                strength = "transitional"
            items.append(evidence("adx", f"ADX({config.adx_period}) is {fmt(adx_now)} ({strength}).", fmt(adx_now)))
        if plus_di is not None and minus_di is not None:
            bias = "bullish" if plus_di > minus_di else "bearish" if minus_di > plus_di else "neutral"
            items.append(
                evidence(
                    "di",
                    f"+DI {fmt(plus_di)} vs -DI {fmt(minus_di)}: {bias} directional bias.",
                    fmt(plus_di - minus_di),
                )
            )

        sar_now = last_value(sar_values)
        sar_side = int(sar_trend[-1]) if sar_trend.size else 0
        if sar_now is not None:
            items.append(
                evidence(
                    "psar",
                    f"Parabolic SAR is {fmt(sar_now)}, {'below' if sar_side > 0 else 'above'} price.",
                    fmt(sar_now),
                )
            )

        upper = last_value(channel["upper"])
        lower = last_value(channel["lower"])
        channel_state = "unavailable"
        breakout: dict[str, Any] | None = None
        if upper is not None and lower is not None:
            if close > upper:
                channel_state = "breakout_up"
            elif close < lower:
                channel_state = "breakout_down"
            elif close >= upper - (upper - lower) * 0.1:
                channel_state = "at_upper"
            elif close <= lower + (upper - lower) * 0.1:
                channel_state = "at_lower"
            else:
                channel_state = "inside"
            items.append(
                evidence(
                    "donchian",
                    f"Donchian({config.donchian_period}) channel {fmt(lower)} – {fmt(upper)}: "
                    f"{channel_state.replace('_', ' ')}.",
                    channel_state,
                )
            )
        # The break is dated at the first bar of the current excursion, not at the
        # last test of the level: that is the bar a trader could have acted on.
        if upper is not None and lower is not None:
            for index in range(arrays.close.size - 1, -1, -1):
                bar_upper = channel["upper"][index]
                bar_lower = channel["lower"][index]
                if not np.isfinite(bar_upper) or not np.isfinite(bar_lower):
                    break
                if arrays.close[index] > bar_upper:
                    breakout = {
                        "side": "up",
                        "index": int(index),
                        "time": arrays.times[index].isoformat(),
                        "level": fmt(float(bar_upper)),
                    }
                elif arrays.close[index] < bar_lower:
                    breakout = {
                        "side": "down",
                        "index": int(index),
                        "time": arrays.times[index].isoformat(),
                        "level": fmt(float(bar_lower)),
                    }
                else:
                    break

        st_now = last_value(st_line)
        st_side = int(st_direction[-1]) if st_direction.size else 0
        st_flip: dict[str, Any] | None = None
        if st_direction.size > 1:
            for index in range(st_direction.size - 1, 0, -1):
                if st_direction[index] != st_direction[index - 1]:
                    st_flip = {
                        "index": int(index),
                        "time": arrays.times[index].isoformat(),
                        "side": "bullish" if st_direction[index] > 0 else "bearish",
                    }
                    break
        if st_now is not None:
            items.append(
                evidence(
                    "supertrend",
                    f"Supertrend({config.supertrend_period}, {config.supertrend_multiplier:g}×ATR) is {fmt(st_now)}; "
                    f"price is {'above' if st_side > 0 else 'below'} it.",
                    fmt(st_now),
                )
            )

        senkou_a = last_value(cloud["senkou_a"])
        senkou_b = last_value(cloud["senkou_b"])
        cloud_state = "unavailable"
        if senkou_a is not None and senkou_b is not None:
            top, bottom = max(senkou_a, senkou_b), min(senkou_a, senkou_b)
            cloud_state = "above_cloud" if close > top else "below_cloud" if close < bottom else "inside_cloud"
            items.append(
                evidence(
                    "ichimoku_cloud",
                    f"Price is {cloud_state.replace('_', ' ')} ({fmt(bottom)} – {fmt(top)}).",
                    cloud_state,
                )
            )

        results = {
            "donchian": {
                "period": config.donchian_period,
                "upper": fmt(upper),
                "lower": fmt(lower),
                "middle": fmt(last_value(channel["middle"])),
                "state": channel_state,
                "breakout": breakout,
                "series": {
                    "upper": series_points(arrays.times, channel["upper"], 40),
                    "lower": series_points(arrays.times, channel["lower"], 40),
                },
            },
            "supertrend": {
                "period": config.supertrend_period,
                "multiplier": config.supertrend_multiplier,
                "value": fmt(st_now),
                "side": "bullish" if st_side > 0 else "bearish" if st_side < 0 else "unavailable",
                "flip": st_flip,
                "series": series_points(arrays.times, st_line, 40),
            },
            "adx": {
                "period": config.adx_period,
                "value": fmt(adx_now),
                "plus_di": fmt(plus_di),
                "minus_di": fmt(minus_di),
                "trend_threshold": config.adx_trend_threshold,
                "weak_threshold": config.adx_weak_threshold,
                "strength": None
                if adx_now is None
                else "trending"
                if adx_now >= config.adx_trend_threshold
                else "directionless"
                if adx_now < config.adx_weak_threshold
                else "transitional",
                "series": series_points(arrays.times, adx_block["adx"], 40),
            },
            "psar": {
                "initial": config.psar_init,
                "step": config.psar_step,
                "maximum": config.psar_max,
                "value": fmt(sar_now),
                "side": "below_price" if sar_side > 0 else "above_price" if sar_side < 0 else "unavailable",
                "series": series_points(arrays.times, sar_values, 20),
            },
            "ichimoku": {
                "tenkan_period": config.ichimoku_tenkan,
                "kijun_period": config.ichimoku_kijun,
                "senkou_b_period": config.ichimoku_senb,
                "displacement": config.ichimoku_displacement,
                "tenkan": fmt(last_value(cloud["tenkan"])),
                "kijun": fmt(last_value(cloud["kijun"])),
                "senkou_a": fmt(senkou_a),
                "senkou_b": fmt(senkou_b),
                "chikou_vs_price": (
                    "above"
                    if arrays.close.size > config.ichimoku_displacement
                    and arrays.close[-1] > arrays.close[-1 - config.ichimoku_displacement]
                    else "below"
                    if arrays.close.size > config.ichimoku_displacement
                    else None
                ),
                "chikou_reference_close": (
                    fmt(float(arrays.close[-1 - config.ichimoku_displacement]))
                    if arrays.close.size > config.ichimoku_displacement
                    else None
                ),
                "price_position": cloud_state,
                "cloud_projection_next_bars": {
                    "senkou_a": [fmt(float(v)) for v in cloud["senkou_a_future"] if np.isfinite(v)],
                    "senkou_b": [fmt(float(v)) for v in cloud["senkou_b_future"] if np.isfinite(v)],
                },
            },
        }
        return ComputeResult(results=results, evidence=items)


class VolumeEngine(BaseEngine):
    id = "technical.volume"
    name = "Volume Indicators"
    category = "technical"
    description = "Volume SMA(20), relative volume, spike/expansion/contraction flags and volume-confirmed direction."
    tags = ("volume", "participation")

    @classmethod
    def minimum_bars(cls, config: IndicatorConfig) -> int:
        return config.volume_sma_period + 1

    def _compute(self, data: MarketData, config: IndicatorConfig, options: Mapping[str, Any]) -> ComputeResult:
        arrays = arrays_for(data)
        average = volume_ind.volume_sma(arrays.volume, config.volume_sma_period)
        relative = volume_ind.relative_volume(arrays.volume, config.volume_sma_period)
        flags = volume_ind.flags(
            relative, config.volume_spike_multiple, config.volume_expansion_multiple, config.volume_contraction_multiple
        )
        trend = volume_ind.volume_trend(average, config.momentum_shift_lookback)
        confirmed = volume_ind.confirmation(arrays.open, arrays.close, relative, config.volume_sma_period)
        relative_now = last_value(relative)
        warnings = []
        if data.volume_kind != "exchange":
            warnings.append(
                warning(
                    "volume_kind",
                    "Volume is "
                    + ("tick" if data.volume_kind == "tick" else "unclassified")
                    + " volume; it measures activity in this feed only and is not exchange-traded size.",
                    {"volume_kind": data.volume_kind, "provider": data.provider},
                )
            )
        items = []
        if relative_now is not None:
            items.append(
                evidence(
                    "relative_volume",
                    f"Relative volume is {fmt(relative_now, 3)}x its {config.volume_sma_period}-bar average.",
                    fmt(relative_now, 3),
                )
            )
        results = {
            "volume_sma": {
                "period": config.volume_sma_period,
                "value": fmt(last_value(average)),
                "series": series_points(arrays.times, average, 30),
            },
            "relative_volume": {
                "period": config.volume_sma_period,
                "value": fmt(relative_now, 3),
                "series": series_points(arrays.times, relative, 40),
            },
            "spike": bool(flags["spike"][-1]) if flags["spike"].size else False,
            "expansion": bool(flags["expansion"][-1]) if flags["expansion"].size else False,
            "contraction": bool(flags["contraction"][-1]) if flags["contraction"].size else False,
            "trend": trend,
            "confirmation": confirmed,
            "volume_kind": data.volume_kind,
            "thresholds": {
                "spike_multiple": config.volume_spike_multiple,
                "expansion_multiple": config.volume_expansion_multiple,
                "contraction_multiple": config.volume_contraction_multiple,
            },
        }
        return ComputeResult(results=results, evidence=items, warnings=warnings)
