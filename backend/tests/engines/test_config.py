"""Central configuration: exact defaults, validation and immutability."""

from __future__ import annotations

import pytest

from app.engines.config import CATALOG, CONFIG_VERSION, DEFAULT_CONFIG, ConfigError, IndicatorConfig, catalog


def test_indicator_defaults_match_the_specification() -> None:
    config = DEFAULT_CONFIG
    assert config.ema_periods == (9, 21, 50, 200)
    assert config.sma_periods == (20, 50, 200)
    assert (config.wma_period, config.vwma_period) == (20, 20)

    assert (config.rsi_period, config.rsi_overbought, config.rsi_midpoint, config.rsi_oversold) == (
        14,
        70.0,
        50.0,
        30.0,
    )
    assert (config.macd_fast, config.macd_slow, config.macd_signal) == (12, 26, 9)
    assert (config.stoch_k, config.stoch_k_smooth, config.stoch_d) == (14, 3, 3)
    assert (config.stoch_overbought, config.stoch_oversold) == (80.0, 20.0)
    assert (config.cci_period, config.cci_overbought, config.cci_oversold) == (20, 100.0, -100.0)
    assert (config.williams_period, config.williams_overbought, config.williams_oversold) == (14, -20.0, -80.0)
    assert (config.roc_period, config.momentum_period) == (12, 10)

    assert (config.atr_period, config.adx_period) == (14, 14)
    assert (config.adx_trend_threshold, config.adx_weak_threshold) == (25.0, 20.0)
    assert (config.bb_period, config.bb_std, config.bb_basis) == (20, 2.0, "sma")
    assert config.hv_lookback == 20

    assert (config.psar_init, config.psar_step, config.psar_max) == (0.02, 0.02, 0.20)
    assert (config.ichimoku_tenkan, config.ichimoku_kijun, config.ichimoku_senb, config.ichimoku_displacement) == (
        9,
        26,
        52,
        26,
    )
    assert (config.volume_sma_period, config.rel_volume_lookback) == (20, 20)
    assert (config.swing_left, config.swing_right) == (2, 2)
    assert config.correlation_window == 50


def test_catalog_documents_every_parameter() -> None:
    entries = catalog()
    assert len(entries) == len(CATALOG)
    for entry in entries:
        assert entry["purpose"]
        assert entry["behavior"]
        assert entry["group"]


def test_overrides_do_not_mutate_the_global_defaults() -> None:
    custom = DEFAULT_CONFIG.with_overrides({"rsi_period": 21, "ema_periods": [5, 13]})
    assert custom.rsi_period == 21
    assert custom.ema_periods == (5, 13)
    assert DEFAULT_CONFIG.rsi_period == 14
    assert DEFAULT_CONFIG.ema_periods == (9, 21, 50, 200)


@pytest.mark.parametrize(
    "overrides",
    [
        {"rsi_period": 0},
        {"rsi_period": "fourteen"},
        {"macd_fast": 30, "macd_slow": 10},
        {"bb_std": -1},
        {"rsi_overbought": 20, "rsi_oversold": 80},
        {"stoch_overbought": 20, "stoch_oversold": 80},
        {"psar_init": 0.5, "psar_max": 0.2},
        {"ichimoku_tenkan": 60},
        {"unknown_parameter": 3},
        {"volume_contraction_multiple": 2.0},
    ],
)
def test_invalid_parameters_raise_explicit_errors(overrides: dict) -> None:
    with pytest.raises(ConfigError):
        DEFAULT_CONFIG.with_overrides(overrides)


def test_config_roundtrip_and_versioning() -> None:
    payload = DEFAULT_CONFIG.to_dict()
    assert payload["version"] == CONFIG_VERSION
    restored = IndicatorConfig.from_dict(payload)
    assert restored == DEFAULT_CONFIG
    assert restored.fingerprint == DEFAULT_CONFIG.fingerprint


def test_fingerprint_changes_with_parameters() -> None:
    other = DEFAULT_CONFIG.with_overrides({"atr_period": 20})
    assert other.fingerprint != DEFAULT_CONFIG.fingerprint
