# Calculation Conventions

Every formula below is implemented in `app/engines/indicators/` and covered by
`tests/engines/test_indicators.py` with hand-computed reference values.

## Series conventions

- Arrays are `float64`, oldest bar first.
- Warm-up values are `NaN`. `None` is emitted at the JSON boundary; a zero is
  never substituted for "not available".
- Timestamps are the **candle opening time** in UTC.
- Recurrence indicators are seeded with a simple average of the first full
  window. Never with the first raw observation.

## Moving averages

| Indicator | Definition | Seeding |
|---|---|---|
| SMA | Arithmetic mean of `period` closes | NaN until full |
| EMA | `α = 2/(period+1)`, `EMA_i = α·c_i + (1-α)·EMA_{i-1}` | `EMA_{p-1} = SMA(c_0..c_{p-1})` |
| WMA | Weights `1..p`, newest gets `p`, denominator `p(p+1)/2` | NaN until full |
| VWMA | `Σ(c·v)/Σv` | NaN when window volume is 0 |

## RSI (Wilder)

1. `Δ_i = c_i − c_{i-1}`; gains `max(Δ,0)`, losses `max(−Δ,0)`.
2. First averages = mean of the first `period` gains/losses (index `period`).
3. Wilder smoothing thereafter: `avg = (avg·(p−1) + x)/p`.
4. `RSI = 100 − 100/(1+RS)`.
5. Edge cases: no gain and no loss → **50**; no loss only → **100**; no gain only → **0**.

Reference check: the classic Wilder dataset yields 70.4641 at the first value
(`avg gain 3.34/14`, `avg loss 1.40/14`).

## MACD

`MACD = EMA(12) − EMA(26)`; `signal = EMA(MACD, 9)` seeded on the first full
window of the MACD line; `histogram = MACD − signal`.

## ATR / True Range

`TR_0 = high_0 − low_0`; for `i>0`, `TR_i = max(h−l, |h−c_{i-1}|, |l−c_{i-1}|)`.
ATR is Wilder-smoothed starting at index `period`, seeded with the mean of
`TR_1..TR_period`.

## ADX

- `+DM = up` when `up > down` and `up > 0`, else 0; `−DM` mirrors it.
- `+DI = 100·Wilder(+DM)/ATR`, `−DI = 100·Wilder(−DM)/ATR`.
- `DX = 100·|+DI − −DI|/(+DI + −DI)`; ADX is Wilder(DX) seeded on the first
  `period` DX values.

## Bollinger Bands

Basis is SMA(20). Dispersion is the **population** standard deviation (`ddof=0`)
of the same window — the original Bollinger convention. `%B = (c − lower)/width`
is `NaN` when the width is zero (a constant tape), while the width itself is
reported as `0.0`.

## Stochastic

Raw `%K = 100·(c − LL)/(HH − LL)` over 14 bars (`NaN` when `HH == LL`).
Smoothed `%K = SMA(raw, 3)`; `%D = SMA(%K, 3)`. The smoothing is computed on the
valid tail only, so warm-up NaNs do not leak.

## CCI

`TP = (h+l+c)/3`; `CCI = (TP − SMA(TP,20)) / (0.015 · mean(|TP − SMA|))` over the
same window. A zero mean deviation yields `NaN`.

## Williams %R

`−100·(HH − c)/(HH − LL)` over 14 bars; `NaN` when the window range is zero.

## ROC and Momentum

`ROC = 100·(c_i/c_{i−n} − 1)`; `Momentum = c_i − c_{i−n}`.

## Parabolic SAR

AF starts at `psar_init`, grows by `psar_step` on each new extreme up to
`psar_max`. Uptrend SAR is clamped by the previous two lows, downtrend SAR by the
previous two highs. Reversal sets SAR to the prior extreme price and resets AF.

## Ichimoku (no look-ahead)

- `tenkan`, `kijun`, `senkou_b` = midpoints of their ranges.
- `senkou_a = (tenkan + kijun)/2`, `senkou_b = midpoint(52)`.
- Cloud plotted at bar `i` uses the raw span computed at `i − displacement`.
- `chikou_plot[i] = close[i + displacement]`. It is a **plot** series: a value at
  index `i` is the close of a later bar and must never be read as known at `i`.
  The engine publishes `chikou_vs_price` for the actual comparison.
- `senkou_a_future` / `senkou_b_future` contain the next `displacement` projected
  values, computed from data up to the last closed bar.

## Volume

- Volume SMA over 20 bars.
- Relative volume compares the current bar against the **previous** 20 bars
  (current bar excluded from its own baseline); `NaN` when that baseline is 0.
- Spike/expansion/contraction are threshold flags on relative volume.
- Volume trend compares the latest average with the average 5 bars earlier
  (±5% dead band).
- Tick volume is never presented as exchange volume; `volume_kind` travels with
  every output and a warning is attached when it is not `exchange`.

## Historical volatility

Sample standard deviation (`ddof=1`) of the last 20 log returns, annualised by
`sqrt(252)` and expressed in percent.

## Correlation

Pearson `r` on closes aligned by **identical UTC timestamps**. No forward
filling. `r` is `None` when either series has zero variance.

## Timeframes

`1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 1w, 1M` (1M = 30 days).
Higher timeframes are aggregated on real UTC bucket boundaries; incomplete
buckets are dropped.
