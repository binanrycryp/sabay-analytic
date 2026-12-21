# Engine Catalog

Configuration version: **1.0.0** · Engines registered: **22**

> Corrected 2026-12-12: this page previously said 14 engines and omitted eight
> that were already registered in `app/engines/bootstrap.py`. The list below is
> verified against `ENGINE_REGISTRY.catalog()`; run `scripts/engine_index.py` to
> regenerate it if a new engine is added.

Every engine returns the same envelope; see `OUTPUT_CONTRACTS.md`. Registration is explicit in
`app/engines/bootstrap.py` — there is no import-time auto-discovery.

## correlation

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `correlation.cross_asset` | Cross-Asset Correlation | 2 | Pearson correlation on timestamp-aligned closes, rolling correlation, strength labelling and correlation-breakdown detection. Correlation is not causation. |

## ict

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `ict.liquidity` | ICT Liquidity & Imbalance | 2 | Buy/sell-side liquidity, equal highs/lows, liquidity pools and sweeps, displacement, fair value gaps and inverse FVGs, premium/discount/equilibrium, dealing range, previous day/week/month and session highs/lows. |

## levels

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `levels.support_resistance` | Support & Resistance | 2 | Clustered confirmed pivots, reaction counting, zone boundaries, last-tested time, breakout state and a documented strength score. |

## mtf

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `mtf.multi_timeframe` | Multi-Timeframe Analysis | 2 | Aggregates or aligns higher timeframes on UTC bucket boundaries, compares trend, structure and momentum, reports confluence and flags timeframe conflicts. |

## price_action

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `price_action.patterns` | Price Action Patterns | 2 | Pin bars, engulfing, inside/outside bars, rejection candles, strong candles, body/wick metrics, range expansion, breakout, false breakout, retest and momentum shift. |

## regime

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `regime.market_regime` | Market Regime | 2 | Trend/range classification from ADX and DI, volatility regime from the ATR percentile, and volume participation. |

## risk

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `risk.plan_validation` | Risk & Plan Validation | 2 | Validates an actionable plan (entry, stop, exactly TP1 and TP2), computes risk/reward, spread and stop-distance checks, position sizing from supplied contract specs, and deterministic stop helpers. |

## smc

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `smc.zones` | SMC Zones | 2 | Displacement-validated order blocks, breaker blocks, mitigation blocks, supply/demand zones, zone invalidation, documented strength scoring and multi-touch analysis. |

## structure

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `structure.market_structure` | Market Structure | 2 | Confirmed swing pivots with HH/HL/LH/LL labelling, BOS, CHoCH, MSS, internal and external structure, plus close-validated structural breaks (wick penetrations are rejected). |

## technical

| Engine ID | Name | Min bars | Description |
|---|---|---|---|
| `technical.momentum` | Momentum Indicators | 2 | RSI(14), MACD(12,26,9), Stochastic(14,3,3), CCI(20), Williams %R(14), ROC(12) and Momentum(10). |
| `technical.moving_averages` | Moving Averages | 2 | EMA 9/21/50/200, SMA 20/50/200, WMA(20) and VWMA(20) with the EMA stack classification. |
| `technical.trend` | Trend Indicators | 2 | ADX(14) with +DI/-DI, Parabolic SAR(0.02/0.02/0.20), Ichimoku(9,26,52,26), a Donchian(20) channel taken over the bars *before* the current one (so a close can break it) and Supertrend(10, 3×ATR) with its flip bar. No look-ahead. |
| `technical.volatility` | Volatility Indicators | 2 | ATR(14) with Wilder smoothing, Bollinger Bands(20,2) and annualised historical volatility(20). |
| `technical.volume` | Volume Indicators | 2 | Volume SMA(20), relative volume, spike/expansion/contraction flags and volume-confirmed direction. |

## Previously undocumented engines (verified 2026-12-12)

| Engine ID | Name | Category | Min bars | Description |
|---|---|---|---|---|
| `bbma.setups` | BBMA Setups | bbma | 2 | Bollinger + MA method: extremes, re-entries, CSA continuation, MSB with momentum confirmation, the MA 'zero' pullback zone, trend agreement. |
| `patterns.harmonic` | Harmonic Patterns | patterns | 40 | Zig-zag legs with Gartley/Bat/Butterfly/Crab/Shark ratio tests, PRZ, invalidation beyond X, confidence from ratio error. |
| `ichimoku.cloud` | Ichimoku Strategy | ichimoku | 60 | Tenkan/Kijun cross with cloud context, Kumo twist, cloud thickness in ATR, Chikou check, five-part agreement score. |
| `levels.pivots` | Pivots & Fibonacci | levels | 40 | Previous day/week levels, floor and Camarilla pivots, Fibonacci retracement/extension with the OTE band. |
| `snr.confluence` | SNR Confluence | snr | 60 | S/R role reversal, psychological round numbers, confluence score counting independent level sources per zone. |
| `volume.profile` | Volume Profile | volume | 60 | Volume-at-price: POC, 70% value area, HVN/LVN, naked POC, acceptance vs rejection (uniform-in-bar approximation). |
| `orderflow.pressure` | Order Flow Pressure | orderflow | 60 | Volume-weighted delta/CVD proxies, imbalance, absorption, effort-vs-result, delta divergence. OHLCV proxies, not exchange order flow. |
| `wyckoff.phase` | Wyckoff Phase | wyckoff | 80 | Trading-range detection with spring, upthrust, sign of strength/weakness, phase lean from the last confirmed event. |

## Registration contract

```python
class BaseEngine(ABC):
    id: str; name: str; version: str; category: str; description: str
    min_bars: int
    def metadata() -> EngineMetadata
    def _compute(data, config, options) -> ComputeResult
    def run(data, *, overrides, options, completed_only, now) -> EngineOutput
```

`run()` owns validation, timing, quality reporting and error mapping. `_compute()` is pure
and must never leak exceptions other than `EngineError` subclasses.