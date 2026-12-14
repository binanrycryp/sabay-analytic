# Detection Rules

Each rule is numeric and reproducible. "Confirmation" is the moment at which the
evidence exists; nothing may be used before it.

## Price action (`price_action.patterns`)

Notation: `body = |c−o|`, `range = h−l`, `upper = h−max(o,c)`,
`lower = min(o,c)−l`.

| Pattern | Condition |
|---|---|
| Bullish pin bar | `lower ≥ pin_wick_ratio·body`, `lower ≥ 0.5·range`, `body/range ≤ 1−strong_body_ratio`, close in the upper third |
| Bearish pin bar | mirrored on the upper wick and lower third |
| Bullish engulfing | previous bar bearish, current bullish, `o ≤ prev.c`, `c ≥ prev.o`, body larger |
| Bearish engulfing | mirrored |
| Inside bar | `h ≤ prev.h` and `l ≥ prev.l` |
| Outside bar | `h > prev.h` and `l < prev.l` |
| Bullish rejection | `lower ≥ 0.6·range` and close within the top 35% |
| Bearish rejection | `upper ≥ 0.6·range` and close within the bottom 35% |
| Strong bullish/bearish | `body/range ≥ strong_body_ratio` in that direction |
| Range expansion | `range ≥ range_expansion_multiple·ATR` |
| Breakout | close beyond the extreme of the previous `breakout_lookback` bars |
| False breakout | wick beyond that extreme and close back inside by `false_breakout_atr·ATR` |
| Retest | within `retest_lookback` bars of a breakout, price touches the level and closes back in the breakout direction |
| Momentum shift | sign change of summed body over `momentum_shift_lookback` bars |

Confirmation timestamp = the next bar's open (the pattern's bar must close first).

## Market structure (`structure.market_structure`)

- Pivot high at `i`: `high[i] >` all `left` previous highs and `≥` all `right`
  following highs. Strict-greater on the left resolves ties to the first pivot.
- `confirm_index = i + right`; a pivot is invisible before that bar closes.
- Labels: `HH/HL` when above the previous pivot of the same kind, else `LH/LL`.
- **BOS**: close beyond an unbroken pivot in the direction of the current trend.
- **CHoCH**: close beyond an unbroken pivot against the current trend.
- **MSS**: a CHoCH whose break bar is also a displacement candle.
- **Wick penetration**: high/low beyond the pivot without a close beyond it —
  recorded separately and never treated as a break.
- Internal structure uses 1/1 pivots; external uses `swing_left`/`swing_right`.

## ICT (`ict.liquidity`)

- Bullish FVG: `low[i] > high[i−2]`; zone `[high[i−2], low[i]]`.
- Bearish FVG: `high[i] < low[i−2]`; zone `[high[i], low[i−2]]`.
- A zone is invalidated by a close beyond its far side.
- Inverse FVG: an opposing zone that price closes through, flipping its role.
- Equal highs/lows: two swings within `tick_size·ticks` or `ATR·tolerance_atr`.
- Liquidity **sweep**: breach of a named level then a close back on the original
  side. A close beyond the level is a **breakout**, reported separately.
- Dealing range: last confirmed swing high/low; premium above equilibrium,
  discount below.
- Previous day/week/month levels use UTC calendar windows.

## SMC (`smc.zones`)

An order block requires all of:

1. displacement: body ≥ `displacement_atr_multiple · ATR`;
2. a close beyond a confirmed swing extreme;
3. an opposing origin candle within `ob_lookback` bars before the displacement;
4. the zone not already traded through by a close.

Breaker = an invalidated zone; mitigation = a zone touched but not invalidated.
Strength score (0..1, ranking only):

```
0.30·min(body_atr,3)/3 + 0.20·(1−age/100) + 0.20·(1−touches/5) + 0.30·(aligned ? 1 : 0.2)
```

## Support/resistance (`levels.support_resistance`)

Confirmed pivots are clustered with `ATR·sr_cluster_tolerance_atr`. A published
level needs `sr_min_reactions` pivots. Strength:

```
0.45·min(reactions,5)/5 + 0.25·min(touches,10)/10 + 0.20·(1−age/200) + 0.10·tightness
```

This is a ranking score, **not** a probability.

## Regime (`regime.market_regime`)

- `ADX ≥ adx_trend_threshold` → trending (direction from +DI/−DI);
  `ADX < adx_weak_threshold` → ranging; otherwise transitional.
- Volatility from the ATR percentile against `high_vol_percentile` /
  `low_vol_percentile` over `regime_lookback`.
- Volume regime from relative volume thresholds.
- Output carries an explicit "not a forecast" disclaimer.

## Multi-timeframe (`mtf.multi_timeframe`)

Higher timeframes are aggregated from completed base candles on UTC boundaries.
Each timeframe votes on EMA alignment, structure and ADX; the result is
`bullish_confluence`, `bearish_confluence`, `conflict` or
`no_directional_confluence`, with every conflict listed.

## Correlation (`correlation.cross_asset`)

Pearson `r` on timestamp-aligned closes over `correlation_window`, plus a rolling
series. `breakdown` is true when the rolling value differs from the long-run
value by at least `correlation_breakdown`. Correlation is never presented as
causation.
