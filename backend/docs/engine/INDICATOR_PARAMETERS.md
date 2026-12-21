# Indicator Parameters

Single source of truth: `app/engines/config.py` (version 1.0.0).

Engines never hard-code a period. A request may override values with `overrides`, which returns a
validated copy — the global defaults are never mutated.

| Key | Default | Range | Group | Purpose | Behaviour |
|---|---|---|---|---|---|
| `ema_periods` | `[9, 21, 50, 200]` | 1 … 2000 | moving_averages | EMA periods published on every moving-average analysis. | Each period is computed independently with an SMA seed over the first `period` closes. |
| `sma_periods` | `[20, 50, 200]` | 1 … 2000 | moving_averages | SMA periods published on every moving-average analysis. | Simple arithmetic mean over the trailing window; NaN until the window is full. |
| `wma_period` | `20` | 2 … 2000 | moving_averages | Weighted moving average period. | Linear weights 1..n with the most recent close weighted n. |
| `vwma_period` | `20` | 2 … 2000 | moving_averages | Volume-weighted moving average period. | sum(close*volume)/sum(volume); NaN when the window volume is zero. |
| `rsi_period` | `14` | 2 … 500 | momentum | RSI lookback. | Wilder smoothing. |
| `rsi_overbought` | `70.0` | 50 … 100 | momentum | RSI upper band. | Above it RSI is stretched long. |
| `rsi_midpoint` | `50.0` | 0 … 100 | momentum | RSI neutral line. | Cross of 50 is the momentum bias line. |
| `rsi_oversold` | `30.0` | 0 … 50 | momentum | RSI lower band. | Below it RSI is stretched short. |
| `macd_fast` | `12` | 2 … 200 | momentum | MACD fast EMA. | Must be smaller than macd_slow. |
| `macd_slow` | `26` | 3 … 400 | momentum | MACD slow EMA. | Must be larger than macd_fast. |
| `macd_signal` | `9` | 2 … 200 | momentum | MACD signal EMA. | EMA of the MACD line. |
| `stoch_k` | `14` | 2 … 200 | momentum | Stochastic raw %K lookback. | Highest high / lowest low window. |
| `stoch_k_smooth` | `3` | 1 … 50 | momentum | Stochastic %K smoothing. | SMA applied to raw %K. |
| `stoch_d` | `3` | 1 … 50 | momentum | Stochastic %D smoothing. | SMA applied to smoothed %K. |
| `stoch_overbought` | `80.0` | 50 … 100 | momentum | Stochastic upper band. | Above it %K is overbought. |
| `stoch_oversold` | `20.0` | 0 … 50 | momentum | Stochastic lower band. | Below it %K is oversold. |
| `cci_period` | `20` | 2 … 500 | momentum | Commodity Channel Index period. | Typical price vs its mean deviation. |
| `cci_overbought` | `100.0` | 0 … 500 | momentum | CCI upper level. | Classic +100 threshold. |
| `cci_oversold` | `-100.0` | -500 … 0 | momentum | CCI lower level. | Classic -100 threshold. |
| `williams_period` | `14` | 2 … 500 | momentum | Williams %R lookback. | Highest high / lowest low window. |
| `williams_overbought` | `-20.0` | -100 … 0 | momentum | Williams %R upper level. | Classic -20 threshold. |
| `williams_oversold` | `-80.0` | -100 … 0 | momentum | Williams %R lower level. | Classic -80 threshold. |
| `roc_period` | `12` | 1 … 500 | momentum | Rate of change lookback. | Percentage change over n bars. |
| `momentum_period` | `10` | 1 … 500 | momentum | Momentum lookback. | close - close[n]. |
| `atr_period` | `14` | 2 … 500 | volatility | ATR lookback. | Wilder smoothing of true range. |
| `adx_period` | `14` | 2 … 500 | volatility | ADX / DI lookback. | Wilder smoothing of DX. |
| `adx_trend_threshold` | `25.0` | 0 … 100 | volatility | ADX trend threshold. | At or above it the market is trending. |
| `adx_weak_threshold` | `20.0` | 0 … 100 | volatility | ADX weak-trend threshold. | Below it the market is directionless. |
| `bb_period` | `20` | 2 … 500 | volatility | Bollinger basis period. | SMA basis, population standard deviation. |
| `bb_std` | `2.0` | 0.1 … 10 | volatility | Bollinger standard-deviation multiplier. | Bands = basis +/- multiplier * std. |
| `bb_basis` | `sma` | - … - | volatility | Bollinger basis type. | Only `sma` is supported in this version. |
| `hv_lookback` | `20` | 2 … 500 | volatility | Historical volatility window. | Std of log returns, annualised by sqrt(252). |
| `psar_init` | `0.02` | 0.001 … 0.5 | trend | Parabolic SAR initial acceleration. | Starts at this value after each reversal. |
| `psar_step` | `0.02` | 0.001 … 0.5 | trend | Parabolic SAR acceleration step. | Added to AF on every new extreme. |
| `psar_max` | `0.2` | 0.01 … 1.0 | trend | Parabolic SAR maximum acceleration. | AF is capped here. |
| `ichimoku_tenkan` | `9` | 2 … 200 | trend | Ichimoku Tenkan-sen period. | Midpoint of the 9-bar range. |
| `ichimoku_kijun` | `26` | 2 … 300 | trend | Ichimoku Kijun-sen period. | Midpoint of the 26-bar range. |
| `ichimoku_senb` | `52` | 2 … 500 | trend | Ichimoku Senkou Span B period. | Midpoint of the 52-bar range. |
| `ichimoku_displacement` | `26` | 1 … 300 | trend | Ichimoku cloud displacement. | Cloud projected forward, Chikou shifted back. |
| `volume_sma_period` | `20` | 2 … 500 | volume | Volume average period. | Baseline for relative volume. |
| `rel_volume_lookback` | `20` | 2 … 500 | volume | Relative volume lookback. | Must equal or exceed the volume average period. |
| `volume_spike_multiple` | `2.0` | 1.0 … 20 | volume | Volume spike multiple. | Relative volume at or above it is a spike. |
| `volume_expansion_multiple` | `1.5` | 1.0 … 10 | volume | Volume expansion multiple. | Relative volume at or above it is expansion. |
| `volume_contraction_multiple` | `0.7` | 0.01 … 1.0 | volume | Volume contraction multiple. | Relative volume at or below it is contraction. |
| `swing_left` | `2` | 1 … 20 | structure | Left bars for a swing pivot. | A pivot needs this many lower/higher bars on the left. |
| `swing_right` | `2` | 1 … 20 | structure | Right bars for a swing pivot. | A pivot is only confirmed after these bars close. |
| `equal_level_tolerance_atr` | `0.1` | 0.0 … 5 | detection | Equal-highs/lows ATR tolerance. | Used when no tick size is supplied. |
| `equal_level_tolerance_ticks` | `2.0` | 0.0 … 100 | detection | Equal-highs/lows tick tolerance. | Used when the instrument tick size is known. |
| `sr_cluster_tolerance_atr` | `0.5` | 0.01 … 5 | detection | Support/resistance clustering width. | Pivots within this distance share one level. |
| `sr_min_reactions` | `2` | 1 … 20 | detection | Minimum reactions for a level. | Fewer reactions are dropped as noise. |
| `sr_max_levels` | `12` | 1 … 100 | detection | Maximum published S/R levels. | Keeps the strongest levels only. |
| `zone_tolerance_atr` | `0.25` | 0.0 … 5 | detection | Zone / tolerance width. | Buffer used when validating zones. |
| `displacement_atr_multiple` | `1.2` | 0.1 … 10 | detection | Displacement candle threshold. | Body at least this many ATRs. |
| `pin_wick_ratio` | `2.0` | 0.5 … 20 | detection | Pin-bar wick/body ratio. | Dominant wick must exceed body by this factor. |
| `strong_body_ratio` | `0.7` | 0.3 … 1.0 | detection | Strong candle body ratio. | Body/range at or above it is strong. |
| `doji_body_ratio` | `0.1` | 0.0 … 0.5 | detection | Doji body ratio. | Body/range at or below it is a doji. |
| `range_expansion_multiple` | `1.5` | 0.5 … 10 | detection | Range expansion multiple. | Range vs ATR at or above it is expansion. |
| `false_breakout_atr` | `0.25` | 0.0 … 5 | detection | False-breakout reclaim buffer. | Close must return this far inside the level. |
| `momentum_shift_lookback` | `5` | 1 … 50 | detection | Momentum shift lookback. | Compares body direction over n bars. |
| `breakout_lookback` | `20` | 2 … 200 | detection | Breakout range lookback. | Close must clear the extreme of this many prior bars. |
| `retest_lookback` | `10` | 1 … 100 | detection | Retest window. | Bars allowed between a breakout and its retest. |
| `ob_lookback` | `10` | 1 … 100 | detection | Order-block search window. | How far before a displacement bar the origin candle may sit. |
| `sweep_lookback` | `10` | 1 … 100 | detection | Liquidity sweep window. | Bars allowed between a liquidity level and its sweep. |
| `regime_lookback` | `50` | 5 … 500 | regime | Regime evaluation window. | ATR percentile and ADX window. |
| `high_vol_percentile` | `0.8` | 0.5 … 1.0 | regime | High-volatility percentile. | ATR percentile at or above it is high vol. |
| `low_vol_percentile` | `0.2` | 0.0 … 0.5 | regime | Low-volatility percentile. | ATR percentile at or below it is low vol. |
| `correlation_window` | `50` | 5 … 1000 | correlation | Rolling correlation window. | Requires this many aligned observations. |
| `correlation_strong` | `0.7` | 0.1 … 1.0 | correlation | Strong correlation threshold. | Absolute Pearson r at or above it. |
| `correlation_breakdown` | `0.3` | 0.0 … 1.0 | correlation | Correlation-breakdown threshold. | Rolling r falling this far below the long-run r. |
| `correlation_min_samples` | `20` | 3 … 1000 | correlation | Minimum correlation samples. | Below it the result is insufficient_data. |

## Cross-parameter validation

- `macd_fast < macd_slow`
- `rsi_oversold < rsi_midpoint < rsi_overbought`
- `stoch_oversold < stoch_overbought`, `cci_oversold < cci_overbought`, `williams_oversold < williams_overbought`
- `bb_basis` supports `sma` only in this version; `bb_std > 0`
- `psar_init <= psar_max`, `psar_step <= psar_max`
- `ichimoku_tenkan < ichimoku_kijun < ichimoku_senb`
- `rel_volume_lookback >= volume_sma_period`
- `volume_contraction_multiple < volume_expansion_multiple`
- `low_vol_percentile < high_vol_percentile`
- `adx_weak_threshold < adx_trend_threshold`
- `correlation_min_samples <= correlation_window`
- `doji_body_ratio < strong_body_ratio`

Resolved defaults fingerprint: `978c5b8c5e857293`

## Baseline values (as specified)

EMA 9/21/50/200 · SMA 20/50/200 · WMA 20 · VWMA 20 · RSI 14 (70/50/30) · MACD 12/26/9 ·
Stochastic 14/3/3 (80/20) · CCI 20 (±100) · Williams %R 14 (−20/−80) · ROC 12 · Momentum 10 ·
ATR 14 · ADX 14 (25/20) · Bollinger 20/2.0 SMA · HV 20 · PSAR 0.02/0.02/0.20 · Ichimoku 9/26/52/26 · Donchian 20 · Supertrend 10/3.0 ·
Volume SMA 20 · Relative volume 20 · Swings 2/2 · Rolling correlation 50.

These are engineering baselines for broad coverage, not claims of optimality.