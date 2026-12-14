# Engine index

Generated from `ENGINE_REGISTRY.catalog()` at engine config `1.0.0`.
Re-run `backend/scripts/engine_index.py` after adding or removing an engine; do not hand-edit.

**22 engines.** Every one reads its periods from `IndicatorConfig` (nothing is hard-coded),
returns `results` plus `evidence` sentences, and reports `insufficient_data` instead of guessing
when the history is shorter than its declared minimum.

| id | category | min bars | description | tags |
| --- | --- | --- | --- | --- |
| `bbma.setups` | bbma | 80 | Bollinger + MA method: extremes, re-entries, CSA continuation, MSB with momentum confirmation, the MA 'zero' pullback zone, and a trend agreement verdict. | bbma, bollinger, moving_average, reentry, msb |
| `correlation.cross_asset` | correlation | 20 | Pearson correlation on timestamp-aligned closes, rolling correlation, strength labelling and correlation-breakdown detection. Correlation is not causation. | correlation, cross_asset |
| `ichimoku.cloud` | ichimoku | 88 | Tenkan/Kijun cross with cloud context, Kumo twist, cloud thickness in ATR, Chikou check and a five-part agreement score. Projection is labelled separately from the plotted cloud. | ichimoku, kumo, tk_cross, chikou |
| `ict.liquidity` | ict | 40 | Buy/sell-side liquidity, equal highs/lows, liquidity pools and sweeps, displacement, fair value gaps and inverse FVGs, premium/discount/equilibrium, dealing range, previous day/week/month and session highs/lows. | ict, liquidity, fvg |
| `levels.pivots` | levels | 40 | Previous day/week levels, classic floor pivots, Camarilla pivots and Fibonacci retracement/extension with the OTE band, all tied to the swing or period they came from. | pivots, fibonacci, levels, camarilla, ote |
| `levels.support_resistance` | levels | 40 | Clustered confirmed pivots, reaction counting, zone boundaries, last-tested time, breakout state and a documented strength score. | levels, support, resistance |
| `mtf.multi_timeframe` | mtf | 40 | Aggregates or aligns higher timeframes on UTC bucket boundaries, compares trend, structure and momentum, reports confluence and flags timeframe conflicts. | mtf, confluence, alignment |
| `orderflow.pressure` | orderflow | 60 | Volume-weighted bar delta and CVD proxies, imbalance, absorption, effort-vs-result and delta divergence. Proxies from OHLCV, explicitly not exchange order flow. | orderflow, delta, cvd, absorption, imbalance |
| `patterns.harmonic` | patterns | 40 | Zig-zag leg measurement with Gartley/Bat/Butterfly/Crab/Shark ratio tests, the PRZ, the invalidation beyond X and a confidence derived from ratio error. | harmonic, gartley, butterfly, bat, crab, prz |
| `price_action.patterns` | price_action | 22 | Pin bars, engulfing, inside/outside bars, rejection candles, strong candles, body/wick metrics, range expansion, breakout, false breakout, retest and momentum shift. | patterns, candles |
| `regime.market_regime` | regime | 55 | Trend/range classification from ADX and DI, volatility regime from the ATR percentile, and volume participation. | regime, volatility, trend |
| `risk.plan_validation` | risk | 16 | Validates an actionable plan (entry, stop, exactly TP1 and TP2), computes risk/reward, spread and stop-distance checks, position sizing from supplied contract specs, and deterministic stop helpers. | risk, plan, sizing |
| `smc.zones` | smc | 40 | Displacement-validated order blocks, breaker blocks, mitigation blocks, supply/demand zones, zone invalidation, documented strength scoring and multi-touch analysis. | smc, order_block, supply_demand |
| `snr.confluence` | snr | 60 | Support/resistance role reversal, psychological round numbers, and a confluence score that counts independent level sources per price zone. | snr, support, resistance, role_reversal, confluence |
| `structure.market_structure` | structure | 30 | Confirmed swing pivots with HH/HL/LH/LL labelling, BOS, CHoCH, MSS, internal and external structure, plus close-validated structural breaks (wick penetrations are rejected). | structure, bos, choch, mss |
| `technical.momentum` | technical | 35 | RSI(14), MACD(12,26,9), Stochastic(14,3,3), CCI(20), Williams %R(14), ROC(12) and Momentum(10). | momentum, oscillators |
| `technical.moving_averages` | technical | 200 | EMA 9/21/50/200, SMA 20/50/200, WMA(20) and VWMA(20) with the EMA stack classification. | trend, averages |
| `technical.trend` | technical | 78 | ADX(14) with +DI/-DI, Parabolic SAR(0.02/0.02/0.20) and Ichimoku(9,26,52,26) with no look-ahead. | trend, adx, ichimoku, psar |
| `technical.volatility` | technical | 22 | ATR(14) with Wilder smoothing, Bollinger Bands(20,2) and annualised historical volatility(20). | volatility, atr, bollinger |
| `technical.volume` | technical | 21 | Volume SMA(20), relative volume, spike/expansion/contraction flags and volume-confirmed direction. | volume, participation |
| `volume.profile` | volume | 60 | Volume-at-price profile: POC, 70% value area, high/low volume nodes, naked POC and acceptance versus rejection. Uniform-in-bar approximation, stated as such. | volume, profile, poc, value_area, hvn, lvn |
| `wyckoff.phase` | wyckoff | 80 | Trading-range detection with spring, upthrust, sign of strength/weakness and a phase lean derived from the last confirmed event. No composite-operator claims. | wyckoff, spring, upthrust, accumulation, distribution |

## What is deliberately missing

* **Elliott wave** - wave counts are not uniquely determined by OHLCV; any automatic labelling
  would be an opinion dressed as data.
* **Live order-book delta** - no adapter here has an L2 feed, so order flow is published only as
  the documented OHLCV proxy in `orderflow.pressure`.
* **News sentiment** - there is no news provider configured; the panel says so rather than scoring
  headlines it does not have.
