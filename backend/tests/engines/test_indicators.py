"""Indicator mathematics verified against hand-computed reference values."""

from __future__ import annotations

import numpy as np
import pytest

from app.engines.indicators import momentum as momentum_ind
from app.engines.indicators import moving_averages as ma_ind
from app.engines.indicators import trend as trend_ind
from app.engines.indicators import volatility as vol_ind
from app.engines.indicators import volume as volume_ind
from app.engines.indicators.numeric import ema, rolling_mean_valid, sma, wilder, wma

# --------------------------------------------------------------------------- SMA


def test_sma_reference_values() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    result = sma(values, 3)
    assert np.isnan(result[0]) and np.isnan(result[1])
    np.testing.assert_allclose(result[2:], [2.0, 3.0, 4.0])


def test_sma_insufficient_data_is_nan_not_zero() -> None:
    result = sma(np.array([1.0, 2.0]), 5)
    assert np.isnan(result).all()


def test_ema_reference_values_with_sma_seed() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    result = ema(values, 3)
    # seed = mean(1,2,3) = 2 ; alpha = 0.5
    np.testing.assert_allclose(result[2:], [2.0, 3.0, 4.0])
    assert np.isnan(result[0]) and np.isnan(result[1])


def test_wma_reference_values() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    result = wma(values, 3)
    np.testing.assert_allclose(result[2:], [14 / 6, 20 / 6, 26 / 6])


def test_vwma_uses_volume_weights() -> None:
    close = np.array([10.0, 20.0, 30.0])
    volume = np.array([1.0, 1.0, 2.0])
    result = ma_ind.vwma(close, volume, 3)
    assert result[-1] == pytest.approx((10 + 20 + 60) / 4)


def test_vwma_zero_volume_window_is_nan() -> None:
    result = ma_ind.vwma(np.array([10.0, 11.0, 12.0]), np.array([0.0, 0.0, 0.0]), 3)
    assert np.isnan(result[-1])


# --------------------------------------------------------------------------- RSI


def test_rsi_all_gains_is_100_and_all_losses_is_0() -> None:
    up = momentum_ind.rsi(np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]), 5)
    down = momentum_ind.rsi(np.array([6.0, 5.0, 4.0, 3.0, 2.0, 1.0]), 5)
    assert up[-1] == pytest.approx(100.0)
    assert down[-1] == pytest.approx(0.0)


def test_rsi_flat_series_is_50() -> None:
    result = momentum_ind.rsi(np.full(20, 42.0), 14)
    assert result[-1] == pytest.approx(50.0)


def test_rsi_wilder_reference_series() -> None:
    # Hand-computed from the classic Wilder example: avg gain 3.34/14, avg loss 1.40/14,
    # RS = 2.3857 -> RSI = 100 - 100/3.3857 = 70.4641.
    closes = np.array(
        [
            44.34,
            44.09,
            44.15,
            43.61,
            44.33,
            44.83,
            45.10,
            45.42,
            45.84,
            46.08,
            45.89,
            46.03,
            45.61,
            46.28,
            46.28,
            46.00,
            46.03,
            46.41,
            46.22,
            45.64,
        ]
    )
    result = momentum_ind.rsi(closes, 14)
    assert result[14] == pytest.approx(70.4641, abs=0.001)


# -------------------------------------------------------------------------- MACD


def test_macd_constant_series_is_zero() -> None:
    line, signal, histogram = momentum_ind.macd(np.full(80, 100.0), 12, 26, 9)
    assert line[-1] == pytest.approx(0.0)
    assert signal[-1] == pytest.approx(0.0)
    assert histogram[-1] == pytest.approx(0.0)


def test_macd_histogram_equals_line_minus_signal() -> None:
    rng = np.random.default_rng(3)
    closes = 100 + np.cumsum(rng.normal(0, 1, 200))
    line, signal, histogram = momentum_ind.macd(closes, 12, 26, 9)
    mask = np.isfinite(signal)
    np.testing.assert_allclose(histogram[mask], line[mask] - signal[mask])


# -------------------------------------------------------------------- ATR / TR


def test_true_range_first_bar_is_high_low() -> None:
    high = np.array([10.0, 12.0])
    low = np.array([8.0, 9.0])
    close = np.array([9.0, 11.0])
    tr = vol_ind.true_range(high, low, close)
    assert tr[0] == pytest.approx(2.0)
    assert tr[1] == pytest.approx(3.0)  # max(12-9, |12-9|, |9-9|)


def test_atr_constant_range_matches_range() -> None:
    size = 40
    high = np.full(size, 105.0)
    low = np.full(size, 95.0)
    close = np.full(size, 100.0)
    atr_values = vol_ind.atr(high, low, close, 14)
    assert atr_values[-1] == pytest.approx(10.0, abs=0.4)


# ------------------------------------------------------------------- Bollinger


def test_bollinger_constant_series_has_zero_width() -> None:
    upper, basis, lower, width, percent_b = vol_ind.bollinger(np.full(40, 50.0), 20, 2.0)
    assert basis[-1] == pytest.approx(50.0)
    assert upper[-1] == pytest.approx(50.0)
    assert lower[-1] == pytest.approx(50.0)
    assert width[-1] == pytest.approx(0.0)
    assert np.isnan(percent_b[-1])


def test_bollinger_uses_population_standard_deviation() -> None:
    closes = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    upper, _basis, lower, _, _ = vol_ind.bollinger(closes, 5, 2.0)
    # population std of 1..5 = sqrt(2)
    assert upper[-1] == pytest.approx(3.0 + 2 * np.sqrt(2.0))
    assert lower[-1] == pytest.approx(3.0 - 2 * np.sqrt(2.0))


# ------------------------------------------------------------------ Stochastic


def test_stochastic_reference() -> None:
    high = np.array([10.0, 11.0, 12.0])
    low = np.array([8.0, 8.0, 8.0])
    close = np.array([9.0, 10.0, 11.5])
    raw, _, _ = momentum_ind.stochastic(high, low, close, 3, 1, 1)
    assert raw[-1] == pytest.approx(100 * (11.5 - 8.0) / (12.0 - 8.0))


def test_stochastic_flat_window_is_nan() -> None:
    high = np.full(10, 10.0)
    low = np.full(10, 10.0)
    close = np.full(10, 10.0)
    raw, _, _ = momentum_ind.stochastic(high, low, close, 3, 1, 1)
    assert np.isnan(raw[-1])


# ------------------------------------------------------------------------- CCI


def test_cci_reference_constant_typical_price_is_nan() -> None:
    high = np.full(30, 10.0)
    low = np.full(30, 10.0)
    close = np.full(30, 10.0)
    result = momentum_ind.cci(high, low, close, 20)
    assert np.isnan(result[-1])


def test_cci_matches_manual_mean_deviation() -> None:
    typical = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    high = typical.copy()
    low = typical.copy()
    close = typical.copy()
    result = momentum_ind.cci(high, low, close, 5)
    mean = 3.0
    mean_deviation = np.mean(np.abs(typical - mean))
    assert result[-1] == pytest.approx((5.0 - mean) / (0.015 * mean_deviation))


# -------------------------------------------------------------- Williams %R


def test_williams_r_reference() -> None:
    high = np.array([10.0, 12.0, 14.0])
    low = np.array([8.0, 8.0, 8.0])
    close = np.array([9.0, 10.0, 11.0])
    result = momentum_ind.williams_r(high, low, close, 3)
    assert result[-1] == pytest.approx(-100 * (14.0 - 11.0) / (14.0 - 8.0))


def test_roc_and_momentum_reference() -> None:
    closes = np.array([10.0, 11.0, 12.0, 13.0])
    roc_values = momentum_ind.roc(closes, 2)
    momentum_values = momentum_ind.momentum(closes, 2)
    assert roc_values[-1] == pytest.approx(100 * (13 / 11 - 1))
    assert momentum_values[-1] == pytest.approx(2.0)


# ------------------------------------------------------------------------- ADX


def test_adx_is_bounded_and_detects_trend() -> None:
    closes = np.linspace(100.0, 160.0, 200)
    high = closes + 0.5
    low = closes - 0.5
    block = momentum_ind.adx_from(high, low, closes, 14)
    adx_now = block["adx"][-1]
    assert 0.0 <= adx_now <= 100.0
    assert adx_now > 25.0
    assert block["plus_di"][-1] > block["minus_di"][-1]


def test_adx_flat_series_is_low() -> None:
    closes = np.full(200, 100.0)
    block = momentum_ind.adx_from(closes + 0.5, closes - 0.5, closes, 14)
    assert np.isnan(block["adx"][-1]) or block["adx"][-1] == pytest.approx(0.0)


# ------------------------------------------------------------------------ PSAR


def test_psar_stays_below_price_in_uptrend() -> None:
    closes = np.linspace(100.0, 200.0, 120)
    sar, trend = trend_ind.psar(closes + 0.5, closes - 0.5, closes, 0.02, 0.02, 0.2)
    assert trend[-1] == 1
    assert sar[-1] < closes[-1]


def test_psar_flips_on_reversal() -> None:
    closes = list(np.linspace(100.0, 150.0, 40)) + list(np.linspace(150.0, 110.0, 40))
    series = np.array(closes)
    sar, trend = trend_ind.psar(series + 0.5, series - 0.5, series, 0.02, 0.02, 0.2)
    assert trend[50] == -1
    assert sar[50] > series[50]


# -------------------------------------------------------------------- Ichimoku


def test_ichimoku_no_lookahead() -> None:
    """Any value plotted at index i must be reproducible from bars <= i."""
    closes = 100 + np.cumsum(np.random.default_rng(11).normal(0, 1, 200))
    high = closes + 1.0
    low = closes - 1.0
    full = trend_ind.ichimoku(high, low, closes, 9, 26, 52, 26)
    cut = 150
    partial = trend_ind.ichimoku(high[: cut + 1], low[: cut + 1], closes[: cut + 1], 9, 26, 52, 26)
    for key in ("tenkan", "kijun", "senkou_a", "senkou_b"):
        value_full = full[key][cut]
        value_partial = partial[key][cut]
        if np.isnan(value_full):
            assert np.isnan(value_partial)
        else:
            assert value_full == pytest.approx(value_partial)


def test_ichimoku_chikou_plot_is_displaced_close() -> None:
    closes = np.linspace(10.0, 20.0, 80)
    cloud = trend_ind.ichimoku(closes + 1, closes - 1, closes, 9, 26, 52, 26)
    # The plot series is historical by construction: index i shows close[i + 26].
    assert cloud["chikou_plot"][10] == pytest.approx(closes[36])


def test_ichimoku_tenkan_is_midpoint_of_nine_bars() -> None:
    closes = np.linspace(10.0, 20.0, 60)
    high = closes + 2.0
    low = closes - 2.0
    cloud = trend_ind.ichimoku(high, low, closes, 9, 26, 52, 26)
    expected = (high[-9:].max() + low[-9:].min()) / 2
    assert cloud["tenkan"][-1] == pytest.approx(expected)


# ----------------------------------------------------------------------- volume


def test_relative_volume_and_spike() -> None:
    volume = np.array([100.0] * 20 + [500.0])
    relative = volume_ind.relative_volume(volume, 20)
    assert relative[-1] == pytest.approx(500.0 / 100.0)  # baseline excludes the current bar
    flags = volume_ind.flags(relative, 2.0, 1.5, 0.7)
    assert bool(flags["spike"][-1]) is True


def test_relative_volume_handles_zero_average() -> None:
    relative = volume_ind.relative_volume(np.zeros(25), 20)
    assert np.isnan(relative[-1])


def test_wilder_seeding_matches_manual_mean() -> None:
    values = np.array([0.0, 2.0, 4.0, 6.0, 8.0, 10.0])
    result = wilder(values, 3, start=1)
    assert result[3] == pytest.approx((2 + 4 + 6) / 3)
    assert result[4] == pytest.approx((4.0 * 2 + 8) / 3)


def test_rolling_mean_valid_respects_nan_prefix() -> None:
    values = np.array([np.nan, np.nan, 1.0, 2.0, 3.0])
    result = rolling_mean_valid(values, 2)
    assert np.isnan(result[2])
    assert result[3] == pytest.approx(1.5)
    assert result[4] == pytest.approx(2.5)


# --------------------------------------------------------------------- donchian


def test_donchian_channel_excludes_the_current_bar() -> None:
    """A channel that contains the current high could never be broken by it."""
    high = np.array([10.0, 11.0, 12.0, 13.0, 99.0])
    low = np.array([5.0, 6.0, 7.0, 8.0, 9.0])
    channel = trend_ind.donchian(high, low, 3)
    # Bar 4's channel covers bars 1..3, so the 99 high is not part of it.
    assert channel["upper"][4] == pytest.approx(13.0)
    assert channel["lower"][4] == pytest.approx(6.0)
    assert channel["middle"][4] == pytest.approx(9.5)


def test_donchian_warmup_is_nan_not_zero() -> None:
    high = np.arange(1.0, 11.0)
    low = high - 1.0
    channel = trend_ind.donchian(high, low, 4)
    assert np.isnan(channel["upper"][:4]).all()
    assert np.isfinite(channel["upper"][4])


def test_donchian_insufficient_data_returns_nan() -> None:
    channel = trend_ind.donchian(np.array([1.0, 2.0]), np.array([0.5, 1.5]), 5)
    assert np.isnan(channel["upper"]).all()


# ------------------------------------------------------------------- supertrend


def _supertrend_fixture(closes: list[float]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    high = np.array([c + 1.0 for c in closes])
    low = np.array([c - 1.0 for c in closes])
    close = np.array(closes)
    atr_values = vol_ind.atr(high, low, close, 5)
    line, direction = trend_ind.supertrend(high, low, close, atr_values, 3.0)
    return line, direction, high, low


def test_supertrend_is_bullish_in_an_uptrend_and_sits_below_price() -> None:
    closes = [100.0 + index for index in range(60)]
    line, direction, _high, low = _supertrend_fixture(closes)
    assert direction[-1] == 1
    assert line[-1] < closes[-1]
    assert line[-1] > low.min()


def test_supertrend_is_bearish_in_a_downtrend_and_sits_above_price() -> None:
    closes = [200.0 - index for index in range(60)]
    line, direction, high, _low = _supertrend_fixture(closes)
    assert direction[-1] == -1
    assert line[-1] > closes[-1]
    assert line[-1] < high.max()


def test_supertrend_flips_when_the_trend_turns() -> None:
    closes = [100.0 + index for index in range(50)] + [149.0 - index * 2 for index in range(30)]
    _line, direction, _high, _low = _supertrend_fixture(closes)
    assert 1 in direction[:50]
    assert direction[-1] == -1
    flips = int(np.sum(direction[1:] != direction[:-1]))
    assert flips >= 1


def test_supertrend_warmup_is_nan_and_zero() -> None:
    closes = [100.0 + index for index in range(30)]
    line, direction, _high, _low = _supertrend_fixture(closes)
    warmup = np.isnan(line)
    assert warmup[0]
    assert np.all(direction[warmup] == 0)
