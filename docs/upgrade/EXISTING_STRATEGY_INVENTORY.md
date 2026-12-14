# Existing strategy inventory

Generated from the code, not from comments: every row below is a registered engine in
`backend/app/engines/analyzers/*` that `ENGINE_REGISTRY.catalog()` returns, and every
"verified status" was produced by actually running it through
`backend/scripts/check_strategies.py` against live provider bars.

- Source of truth: `ENGINE_REGISTRY` (22 engines, config version `1.0.0`).
- Parameters: all periods live in `IndicatorConfig` (`backend/app/engines/config.py`); nothing is
  hard-coded per engine. The full parameter snapshot is available at `/engines/parameters`.
- Minimum bars below are the *computed* requirement for the current config
  (`EngineClass.minimum_bars(cfg)`), not the class constant.
- Category is the Technical Analyst's presentation category (see
  `backend/app/services/six_agents.py:STRATEGY_SPECS`), chosen from what each engine actually computes.

| # | id | name | category | min bars | verified status |
|---|---|---|---|---|---|
| 1 | `bbma.setups` | BBMA Setups | Trend Following | 80 | runs and answers |
| 2 | `correlation.cross_asset` | Cross-Asset Correlation | Indicator-Based | 20 | runs and answers |
| 3 | `ichimoku.cloud` | Ichimoku Strategy | Trend Following | 88 | runs and answers |
| 4 | `ict.liquidity` | ICT Liquidity & Imbalance | ICT | 40 | runs and answers |
| 5 | `levels.pivots` | Pivots & Fibonacci | Support and Resistance | 40 | runs and answers |
| 6 | `levels.support_resistance` | Support & Resistance | Support and Resistance | 40 | runs and answers |
| 7 | `mtf.multi_timeframe` | Multi-Timeframe Analysis | Trend Following | 40 | runs and answers |
| 8 | `orderflow.pressure` | Order Flow Pressure | Indicator-Based | 60 | runs and answers |
| 9 | `patterns.harmonic` | Harmonic Patterns | Price Action | 40 | runs and answers |
| 10 | `price_action.patterns` | Price Action Patterns | Price Action | 22 | runs and answers |
| 11 | `regime.market_regime` | Market Regime | Indicator-Based | 55 | runs and answers |
| 12 | `risk.plan_validation` | Risk & Plan Validation | Risk | 16 | validator — refuses without a plan (by design) |
| 13 | `smc.zones` | SMC Zones | SMC | 40 | runs and answers |
| 14 | `snr.confluence` | SNR Confluence | Support and Resistance | 60 | runs and answers |
| 15 | `structure.market_structure` | Market Structure | Price Action | 30 | runs and answers |
| 16 | `technical.momentum` | Momentum Indicators | Momentum | 35 | runs and answers |
| 17 | `technical.moving_averages` | Moving Averages | Trend Following | 200 | `INSUFFICIENT_DATA` on intraday gold (Biquote 15m archive is 192 bars); runs on 1d / crypto / FX |
| 18 | `technical.trend` | Trend Indicators | Indicator-Based | 78 | runs and answers |
| 19 | `technical.volatility` | Volatility Indicators | Indicator-Based | 22 | runs and answers |
| 20 | `technical.volume` | Volume Indicators | Indicator-Based | 21 | `NOT_APPLICABLE` when the feed carries no volume |
| 21 | `volume.profile` | Volume Profile | Indicator-Based | 60 | `NOT_APPLICABLE` when the feed carries no volume |
| 22 | `wyckoff.phase` | Wyckoff Phase | Trend Reversal | 80 | runs and answers |

`orderflow.pressure` is volume-based too and is reported `NOT_APPLICABLE` on a volume-less feed.

## Entry / confirmation / invalidation per strategy

The Technical Analyst publishes these strings for every strategy it evaluates. They are rendered
from `STRATEGY_SPECS` in `backend/app/services/six_agents.py` and describe what each engine
actually computes (verified against `app/engines/analyzers/*`).

| id | entry condition | confirmation | invalidation |
|---|---|---|---|
| `bbma.setups` | Bollinger extreme, then re-entry inside the bands with the MA stack aligned | re-entry/CSA event with momentum above the BBMA ATR filter | close back beyond the extreme |
| `ichimoku.cloud` | price on one side of the Kumo with a Tenkan/Kijun cross | five-part agreement (cloud, cross, Chikou, twist, thickness) | close through Kijun or back inside the cloud |
| `structure.market_structure` | HH/HL (bullish) or LH/LL (bearish) external structure | close-validated BOS/CHoCH in the same direction | opposite structural break on a close |
| `smc.zones` | price returns to a displacement-validated order block / zone | zone still valid and untapped, reaction inside it | zone traded through |
| `ict.liquidity` | liquidity sweep of BSL/SSL followed by displacement | sweep plus the FVG left by the displacement candle | acceptance beyond the swept level |
| `levels.support_resistance` | reaction at a clustered pivot zone | rejection candle at the zone edge | close beyond the zone with follow-through |
| `levels.pivots` | test of a classic/Camarilla pivot or a Fibonacci OTE band | reaction in the higher-timeframe direction | level traded through on a close |
| `snr.confluence` | several independent level sources cluster | reaction at the confluence zone | price accepts beyond the zone |
| `mtf.multi_timeframe` | higher-timeframe direction with a lower-timeframe trigger | confluence across the requested timeframes | higher timeframe flips |
| `price_action.patterns` | candle pattern or breakout/retest | pattern flagged confirmed by the next candle | pattern extreme taken out before confirmation |
| `patterns.harmonic` | completed harmonic pattern with price in the PRZ | reaction at the PRZ | price beyond X |
| `wyckoff.phase` | spring/upthrust inside a verified range | sign of strength/weakness after the event | range boundary broken against the event |
| `regime.market_regime` | not a trigger: classifies trend/range and volatility | ADX/DI plus ATR percentile | regime change |
| `technical.trend` | ADX/DI direction with PSAR and Ichimoku agreement | indicators agree in one direction | DI cross or PSAR flip |
| `technical.momentum` | RSI/MACD/Stochastic/CCI/W%R/ROC agree | momentum agreement without an exhausted extreme | momentum flip through the midpoint |
| `technical.moving_averages` | EMA/SMA stack aligned with price | stack order plus VWMA agreement | stack order broken by a close |
| `technical.volatility` | not a trigger: sizes stops, flags expansion/compression | ATR percentile and Bollinger width | volatility regime change |
| `technical.volume` | volume expansion in the direction of the move | relative volume above the expansion multiple | volume divergence |
| `orderflow.pressure` | delta/CVD proxy imbalance | absorption or effort-vs-result agreement | delta divergence |
| `volume.profile` | price at a value-area edge or high-volume node | acceptance beyond the POC | rejection back through the POC |
| `correlation.cross_asset` | not a trigger: measures cross-asset correlation | rolling correlation strength and stability | correlation breakdown |
| `risk.plan_validation` | validates an existing plan | entry/SL/TP ordering plus R:R floors | any hard risk gate failing |

## Status vocabulary used by the Technical Analyst

`DETECTED` → `CONFIRMED` → (or) `INVALIDATED`; `DEVELOPING`, `NO_SETUP`, `NOT_APPLICABLE`,
`INSUFFICIENT_DATA` are used when they are the true answer. A detected pattern is never promoted
to a confirmed setup by the panel: confirmation requires the engine's own confirmed event
(`price_action` confirmed flag, a structural break, a BBMA re-entry/MSB, a Wyckoff event, or a
valid SMC zone).

## Known implementation gaps (documented, not hidden)

- `technical.moving_averages` cannot run on intraday gold because Biquote's 15m archive is 192 bars
  and SMA200 needs 200. The engine says so; nothing is fabricated.
- Volume-based strategies are `NOT_APPLICABLE` on feeds without volume (CFD/OTC gold, FX).
- No Elliott Wave, no L2 order-flow, no news-scoring model — see `KNOWN_ISSUES.md`.
