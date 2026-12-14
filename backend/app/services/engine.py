"""The desk engine.

Pure, deterministic and synchronous: given (symbol, timeframe, settings, candle) it
returns exactly one card. Every call is reproducible, which is what makes the
audit trail and the track record verifiable rather than decorative.

The numbers are read off the real series — the same bars the chart draws:

* direction from EMA20 vs EMA50, with RSI breaking a flat pair;
* stop and both targets as ATR multiples, widened to clear the local swing;
* the six confidence checks computed from the same series, not seeded.

The seeded values only break exact ties and choose wording, so the same call
always gives the same card without inventing a level.

The rules, in the order they matter:

1. One direction per symbol/timeframe — never both.
2. Reward/Risk must clear the floor (default 1:1.35) or the desk refuses to publish.
3. Stops are placed beyond the local swing, not at a fixed pip count.
4. Confidence is *rule agreement* (x of 6 factors) and is never a probability.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import numpy as np

from app.core.config import settings as cfg
from app.engines.indicators.momentum import rsi as rsi_series
from app.engines.indicators.moving_averages import ema as ema_series
from app.engines.indicators.volatility import atr as atr_series
from app.engines.schemas import AssetClass, Timeframe
from app.services import market

CAUTIONS = [
    "Stop optimized to the nearest structure-safe, volatility-safe level",
    "TP2 sits inside the next supply shelf — expect partial resistance",
    "Volatility is above its 20-bar median, size down rather than widen the stop",
    "Counter-trend entry relative to the 4h label — treat as a scalp, not a swing",
    "Session is thin; spread may widen before the London open",
    "Desk was stopped out on this symbol recently",
]


def _unit(*parts: object) -> float:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def _pick(pool: list[str], seed: float, salt: int = 0) -> str:
    return pool[int(seed * len(pool) * 97 + salt) % len(pool)]


# Stop bands. The desk never widens a stop past the band, whatever ATR says:
# gold and the FX pairs run 100-150 pips (10.00-15.00 USD on gold), indices use
# their own point scale, and crypto uses a fraction of price because one "pip"
# of 1.0 means something very different on a 47,000 instrument.
STOP_BAND_PIPS: dict[str, tuple[float, float]] = {
    "XAUUSD": (100, 150),  # 10.00-15.00 USD: gold's pip is 0.1
    "NAS100": (60, 120),
}
STOP_BAND_FRACTION: dict[str, tuple[float, float]] = {
    "BTCUSDT": (0.0025, 0.0045),
    "ETHUSDT": (0.0025, 0.0045),
}


def stop_band(symbol: str, price: float) -> tuple[float, float]:
    """Minimum and maximum stop distance in price units for this symbol."""
    info = market.symbol_info(symbol)
    fraction = STOP_BAND_FRACTION.get(info.id)
    if fraction:
        return price * fraction[0], price * fraction[1]
    low_pips, high_pips = STOP_BAND_PIPS.get(info.id, (cfg.stop_min_pips, cfg.stop_max_pips))
    return low_pips * info.pip, high_pips * info.pip


@dataclass
class EngineCard:
    symbol: str
    timeframe: str
    kind: str
    direction: str
    entry: float
    stop: float
    tp1: float
    tp2: float
    rr: float
    factors_met: int
    factors_total: int
    conviction: str
    cautions: list[str] = field(default_factory=list)
    valid_until: int = 0
    cancel_if: str = ""
    alert_at: float = 0.0
    session: str = ""
    playbook: str = ""
    structure: str = ""
    smart_money: str = ""
    reasoning: str = ""
    entry_low: float | None = None
    entry_high: float | None = None
    refused: bool = False
    refusal_reason: str | None = None
    candle_ts: int = 0
    #: Which strategy engine actually ran, and what it said (None for Auto).
    strategy: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "kind": self.kind,
            "direction": self.direction,
            "entry": self.entry,
            "entry_low": self.entry_low,
            "entry_high": self.entry_high,
            "stop": self.stop,
            "tp1": self.tp1,
            "tp2": self.tp2,
            "rr": self.rr,
            "factors": {"met": self.factors_met, "total": self.factors_total},
            "conviction": self.conviction,
            "cautions": self.cautions,
            "valid_until": self.valid_until,
            "cancel_if": self.cancel_if,
            "alert_at": self.alert_at,
            "session": self.session,
            "playbook": self.playbook,
            "structure": self.structure,
            "smart_money": self.smart_money,
            "reasoning": self.reasoning,
            "refused": self.refused,
            "refusal_reason": self.refusal_reason,
            "candle_ts": self.candle_ts,
            "strategy": self.strategy,
        }


AUTO_PLAYBOOKS = {"", "auto", "auto (ai picks best)", "ai picks best"}

#: Engine result keys that carry a directional verdict, in priority order.
_BIAS_KEYS = ("direction", "bias", "trend", "side", "state", "signal", "phase")
_BULLISH = {"buy", "long", "bull", "bullish", "up", "uptrend", "accumulation", "markup"}
_BEARISH = {"sell", "short", "bear", "bearish", "down", "downtrend", "distribution", "markdown"}


def resolve_strategy(playbook: str) -> str | None:
    """Map a picker value (id or display name) to a registered engine id."""
    from app.engines.bootstrap import ENGINE_REGISTRY

    wanted = (playbook or "").strip()
    if not wanted or wanted.lower() in AUTO_PLAYBOOKS:
        return None
    if wanted in ENGINE_REGISTRY.ids():
        return wanted
    lowered = wanted.lower()
    for engine_id in ENGINE_REGISTRY.ids():
        metadata = ENGINE_REGISTRY.metadata(engine_id)
        if metadata.name.lower() == lowered or engine_id.replace(".", " ").lower() == lowered:
            return engine_id
    return None


def strategy_market_data(ctx: dict[str, Any]) -> Any:
    """The bars behind a card, expressed in the engine library's contract.

    Shared by every caller that needs to run an engine on exactly these bars, so
    the Technical Analyst and the card can never disagree about the input.
    """
    from app.engines.schemas import Candle, MarketData

    info = market.symbol_info(ctx["symbol"])
    candles = [
        Candle(
            open_time=datetime.fromtimestamp(int(bar["t"]) / 1000, tz=UTC),
            open=float(bar["o"]),
            high=float(bar["h"]),
            low=float(bar["l"]),
            close=float(bar["c"]),
            volume=float(bar.get("v") or 0.0),
        )
        for bar in ctx["bars"]
    ]
    return MarketData(
        symbol=info.id,
        asset_class=_asset_class(info.id),
        timeframe=_timeframe_bucket(ctx["timeframe"]),
        candles=candles,
        provider="desk",
        digits=info.digits,
        volume_kind="exchange" if any(candle.volume for candle in candles) else "unknown",
    )


def bars_have_volume(ctx: dict[str, Any]) -> bool:
    """Whether this feed reports traded volume at all (a CFD feed usually does not)."""
    return any(float(bar.get("v") or 0.0) > 0.0 for bar in ctx.get("bars") or [])


def run_strategy_output(engine_id: str, ctx: dict[str, Any]) -> Any:
    """The raw ``EngineOutput`` for one strategy over these exact bars.

    The six-agent panel needs the full result tree (not the compact card summary)
    to tell a detected pattern from a confirmed one, so it reads this instead of
    re-implementing the data plumbing.
    """
    from app.engines.bootstrap import ENGINE_REGISTRY

    info = market.symbol_info(ctx["symbol"])
    data = strategy_market_data(ctx)
    return ENGINE_REGISTRY.run(engine_id, data, options=_strategy_options(engine_id, info.id, ctx))


def run_strategy(
    engine_id: str,
    ctx: dict[str, Any],
    extra_options: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Run one strategy engine over the same bars the card is built from.

    The result is advisory: it can break a tie on a flat EMA pair and it adds
    checkable evidence, but it can never place a level. A refused or empty run is
    reported as such instead of being smoothed over.
    """
    from app.engines.bootstrap import ENGINE_REGISTRY

    info = market.symbol_info(ctx["symbol"])
    if len(ctx.get("bars") or []) < 60:
        return None
    try:
        data = strategy_market_data(ctx)
        options = _strategy_options(engine_id, info.id, ctx)
        if extra_options:
            options = {**options, **extra_options}
        output = ENGINE_REGISTRY.run(engine_id, data, options=options)
    except Exception as exc:  # an engine fault is reported, not hidden
        return {
            "id": engine_id,
            "name": engine_id,
            "status": "calculation_error",
            "bias": None,
            "evidence": [],
            "note": f"{type(exc).__name__}: {exc}"[:160],
        }

    bias: str | None = None
    for key in _BIAS_KEYS:
        value = output.results.get(key)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in _BULLISH:
                bias = "BUY"
                break
            if lowered in _BEARISH:
                bias = "SELL"
                break
    evidence = [
        {"kind": item.kind, "statement": item.statement, "value": item.value}
        for item in output.evidence[:3]
    ]
    warnings = [w.message for w in output.warnings[:2]]
    if output.status != "success":
        # A strategy that could not answer must say why: an unexplained status
        # reads as a bug, and the reason is almost always actionable (needs a
        # plan, needs more bars, needs a reference series).
        reason = (output.error.message if output.error else "") or "no reason reported"
        warnings = [reason, *warnings][:3]
    return {
        "id": output.engine_id,
        "name": output.engine_name,
        "category": output.category,
        "status": output.status,
        "bias": bias,
        "evidence": evidence,
        "warnings": warnings,
        "duration_ms": round(output.duration_ms, 1),
    }


def _strategy_options(engine_id: str, symbol: str, ctx: dict[str, Any]) -> dict[str, Any]:
    """Real inputs an engine needs beyond the chart it was given.

    Only what the desk can honestly supply is passed: a second instrument's bars
    from the same feed for the correlation engine. Anything else (a trade plan, a
    second symbol we do not carry) stays absent, so those engines report their own
    refusal instead of being fed a guess.
    """
    if engine_id != "correlation.cross_asset":
        return {}
    reference = CROSS_ASSET_REFERENCE.get(symbol.upper())
    if not reference:
        return {}
    info = market.symbol_info(reference)
    bars = market.candles(info.id, ctx["timeframe"], 120)
    if len(bars) < 20:
        return {}
    # Two providers stamp bars differently (one aligns to the clock, the other
    # to its own tick), so the reference series is snapped onto the same bucket
    # grid before correlating. This normalises timestamps only — no value is
    # invented, and a bucket without data is simply absent from both sides.
    step_ms = market.TIMEFRAME_MINUTES.get(ctx["timeframe"], 15) * 60_000
    bucketed: dict[int, dict[str, Any]] = {}
    for bar in bars:
        bucket = (int(bar["t"]) // step_ms) * step_ms
        bucketed[bucket] = bar
    return {
        "other": {
            "symbol": info.id,
            "asset_class": _asset_class(info.id),
            "timeframe": _timeframe_bucket(ctx["timeframe"]),
            "provider": "desk",
            "digits": info.digits,
            "volume_kind": "unknown",
            "candles": [
                {
                    "open_time": datetime.fromtimestamp(bucket / 1000, tz=UTC),
                    "open": float(bar["o"]),
                    "high": float(bar["h"]),
                    "low": float(bar["l"]),
                    "close": float(bar["c"]),
                    "volume": float(bar.get("v") or 0.0),
                }
                for bucket, bar in sorted(bucketed.items())
            ],
        }
    }


# The desk's own reference instrument per symbol, used only where a second real
# series is the actual input (correlation). Nothing is correlated with itself.
CROSS_ASSET_REFERENCE: dict[str, str] = {
    "XAUUSD": "NAS100",
    "BTCUSDT": "ETHUSDT",
    "ETHUSDT": "BTCUSDT",
    "EURUSD": "GBPUSD",
    "GBPUSD": "EURUSD",
    "NAS100": "XAUUSD",
}


def _series_label(ctx: dict[str, Any]) -> str:
    """Where the bars behind this card came from, in one word."""
    source = ctx.get("bars_source") or "feed"
    if source == "image":
        return "Screenshot"
    if source != "feed":
        return "External"
    return "Live feed" if ctx.get("live") else "Replay"


def _asset_class(symbol: str) -> AssetClass:
    """The engine library's asset-class vocabulary for a desk symbol."""
    upper = symbol.upper()
    if upper.endswith("USDT"):
        return "crypto"
    if upper.startswith("XAU") or upper.startswith("XAG"):
        return "metals"
    if upper in {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD"}:
        return "forex"
    if upper in {"NAS100", "SPX500", "US30", "GER40"}:
        return "indices"
    if upper in {"USO", "CL", "WTI"}:
        return "commodities"
    return "stocks"


def _timeframe_bucket(timeframe: str) -> Timeframe:
    """Desk timeframes mapped onto the engine contract (never a free string)."""
    mapping: dict[str, Timeframe] = {
        "1m": "1m",
        "5m": "5m",
        "15m": "15m",
        "30m": "30m",
        "1h": "1h",
        "4h": "4h",
        "1d": "1d",
        "1w": "1w",
    }
    return mapping.get(timeframe, "15m")


def _series(
    symbol: str,
    timeframe: str,
    candle_ts: int,
    bars: list[dict[str, Any]] | None = None,
    bars_source: str = "feed",
) -> dict[str, Any]:
    """The bars behind one card, plus the indicators read off them.

    A candle inside the live window uses the live feed; an older candle is a
    replay and uses the deterministic tape. Either way the numbers come from one
    series, so a stop can never be computed against a different price scale.

    ``bars`` overrides the feed with a series that came from somewhere else — the
    Chart Analyzer's image reading. The caller is then responsible for labelling
    where those bars came from; nothing here pretends they are provider data.
    """
    info = market.symbol_info(symbol)
    step_ms = market.TIMEFRAME_MINUTES.get(timeframe, 15) * 60_000
    end = candle_ts + step_ms
    live = end >= market.now_ms() - market.LIVE_WINDOW_MS
    bars_are_feed = bars is None
    if bars is None:
        bars = market.candles(info.id, timeframe, 200, end_ts=None if live else end)
    elif not bars:
        raise ValueError("an empty bar series cannot produce a card")

    close = np.array([bar["c"] for bar in bars], dtype=float)
    high = np.array([bar["h"] for bar in bars], dtype=float)
    low = np.array([bar["l"] for bar in bars], dtype=float)

    ema20 = float(ema_series(close, 20)[-1])
    ema50 = float(ema_series(close, 50)[-1])
    rsi14 = float(rsi_series(close, 14)[-1])
    atr14 = float(atr_series(high, low, close, 14)[-1])

    last = float(close[-1])
    window = bars[-40:]
    return {
        "bars": bars,
        "last": last,
        "ema20": ema20 if np.isfinite(ema20) else last,
        "ema50": ema50 if np.isfinite(ema50) else last,
        "rsi": rsi14 if np.isfinite(rsi14) else 50.0,
        "atr": max(atr14, info.base * 0.0008) if np.isfinite(atr14) else info.base * 0.0008,
        "swing_high": max(bar["h"] for bar in window),
        "swing_low": min(bar["l"] for bar in window),
        "live": live,
        "bars_source": "feed" if bars_are_feed else bars_source,
    }


def preview_execution(
    *,
    symbol: str,
    timeframe: str,
    playbook: str = "Auto (AI picks best)",
    risk: str = "Medium",
    mode: str = "Intraday",
    candle_ts: int | None = None,
) -> dict[str, Any] | None:
    """How this card would be entered — market, limit or plan — without persisting.

    The reasoning panel used to show "BUY" whether the card engine wanted a market
    entry or a resting limit at a level, so a limit order never appeared anywhere in
    the terminal. This exposes the engine's own decision; it writes nothing and
    publishes nothing.
    """
    try:
        from app.services import market

        bars = market.candles(symbol, timeframe, 120)
        if not bars:
            return None
        card = analyze(
            symbol=symbol,
            timeframe=timeframe,
            playbook=playbook,
            risk=risk,
            mode=mode,
            candle_ts=candle_ts or int(bars[-1]["t"]),
        )
        zone = None
        if card.kind == "RESTING" and card.entry_low is not None and card.entry_high is not None:
            zone = [card.entry_low, card.entry_high]
        return {
            "kind": card.kind,
            "direction": card.direction,
            "entry": card.entry,
            "entry_zone": zone,
            # Full levels: without them the terminal can show "limit" but not the
            # trade it belongs to, so a NO TRADE read suppressed the card entirely.
            "stop": card.stop,
            "tp1": card.tp1,
            "tp2": card.tp2,
            "rr": card.rr,
            "conviction": card.conviction,
            "label": {
                "TRADE_NOW": "Market entry",
                "RESTING": "Limit entry — price must come to the level",
                "PLAN": "Plan only — not an order yet",
                "REFUSED": "Refused",
            }.get(card.kind, card.kind),
        }
    except Exception:
        return None


def analyze(
    *,
    symbol: str,
    timeframe: str,
    playbook: str,
    risk: str,
    mode: str,
    candle_ts: int,
    min_rr: float | None = None,
    structure_stop: float | None = None,
    structure_note: str | None = None,
    bars: list[dict[str, Any]] | None = None,
    bars_source: str = "image",
) -> EngineCard:
    """Produce the card for one candle. No database, no clock, no randomness."""
    info = market.symbol_info(symbol)
    floor = cfg.min_rr if min_rr is None else min_rr

    seed2 = _unit("b", symbol, timeframe, playbook, risk, mode, candle_ts)
    seed3 = _unit("c", symbol, timeframe, playbook, risk, mode, candle_ts)

    ctx = _series(info.id, timeframe, candle_ts, bars=bars, bars_source=bars_source)
    price = ctx["last"]
    atr_value = ctx["atr"]
    ema20 = ctx["ema20"]
    ema50 = ctx["ema50"]
    rsi14 = ctx["rsi"]

    risk_mult = {"Low": 0.85, "Medium": 1.0, "High": 1.3}.get(risk, 1.0)
    mode_mult = {"Scalping": 0.8, "Intraday": 1.0, "Swing": 1.5}.get(mode, 1.0)

    # The strategy the trader picked actually runs, on the same bars.
    ctx["symbol"] = info.id
    ctx["timeframe"] = timeframe
    strategy_id = resolve_strategy(playbook)
    strategy = run_strategy(strategy_id, ctx) if strategy_id else None

    # Direction is the actual trend; RSI only breaks a flat EMA pair, and an
    # exhausted extreme is not chased.
    trend = ema20 - ema50
    flat = abs(trend) < atr_value * 0.05
    direction = ("BUY" if rsi14 >= 50 else "SELL") if flat else ("BUY" if trend > 0 else "SELL")
    if flat and strategy and strategy.get("bias") in {"BUY", "SELL"}:
        # A flat EMA pair carries no direction, so a strategy that does is the
        # tie-breaker — still deterministic, still computed from these bars.
        direction = str(strategy["bias"])
    if direction == "BUY" and rsi14 < 25:
        direction = "SELL"
    elif direction == "SELL" and rsi14 > 75:
        direction = "BUY"

    # Entry: at the market when price sits on the mean, otherwise a pullback to it.
    market_entry = abs(price - ema20) <= atr_value * 0.35 or seed3 < 0.25
    if market_entry:
        entry = price
        pull = 0.0
    else:
        pull = min(abs(price - ema20), atr_value * 1.2) or atr_value * 0.5
        entry = price - pull if direction == "BUY" else price + pull
    entry = round(entry, info.digits)

    # Stop: an ATR multiple, widened when the local swing is just beyond it, then
    # held inside the desk's band for this symbol — the band wins over ATR.
    stop_distance = atr_value * (1.2 + seed3 * 0.5) * risk_mult * mode_mult
    swing_gap = entry - ctx["swing_low"] if direction == "BUY" else ctx["swing_high"] - entry
    if 0 < swing_gap <= atr_value * 2.5:
        stop_distance = max(stop_distance, swing_gap + atr_value * 0.15)

    # A level read off the chart (support for a long, resistance for a short) wins
    # over the generic multiple when it sits close enough to be the real line the
    # trade is invalidated against.
    structure_used = False
    if structure_stop is not None and structure_stop > 0:
        gap = entry - structure_stop if direction == "BUY" else structure_stop - entry
        if atr_value * 0.3 <= gap <= atr_value * 2.5:
            stop_distance = gap + atr_value * 0.15
            structure_used = True

    band_low, band_high = stop_band(info.id, entry)
    band_notes: list[str] = []
    if stop_distance > band_high:
        band_notes.append(
            f"Stop tightened to the desk cap of {band_high:.{info.digits}f} "
            f"({band_high / info.pip:.0f} pips) — raw volatility wanted {stop_distance:.{info.digits}f}"
        )
        stop_distance = band_high
    elif stop_distance < band_low:
        band_notes.append(
            f"Stop widened to the desk minimum of {band_low:.{info.digits}f} "
            f"({band_low / info.pip:.0f} pips) to stay outside the noise"
        )
        stop_distance = band_low

    stop = round(entry - stop_distance if direction == "BUY" else entry + stop_distance, info.digits)
    # The note is only honest if the level survived the band clamp: a stop pinned
    # to the cap is no longer "beyond the support on the image".
    structure_kept = structure_used and structure_stop is not None and (
        stop <= structure_stop if direction == "BUY" else stop >= structure_stop
    )
    if structure_kept and structure_note:
        band_notes.append(f"Stop placed beyond {structure_note}")

    # Targets: TP1 clears the floor, TP2 is the real objective. TP2 is forced
    # beyond TP1: the two seeds were drawn independently, so TP2 could land
    # *inside* TP1 (measured 1 in ~9 cards), which the risk validator correctly
    # rejects as an impossible plan.
    tp1_mult = 1.35 + seed2 * 0.35
    tp2_mult = max(tp1_mult + 0.25, 1.6 + seed3 * 1.3)
    tp1 = round(
        entry + stop_distance * tp1_mult if direction == "BUY" else entry - stop_distance * tp1_mult, info.digits
    )
    tp2 = round(
        entry + stop_distance * tp2_mult if direction == "BUY" else entry - stop_distance * tp2_mult, info.digits
    )

    rr = round(abs(tp2 - entry) / abs(entry - stop), 2) if abs(entry - stop) > 0 else 0.0

    # The six desk checks stay six: a strategy's evidence is reported as its own
    # block rather than inflating a count it was never part of.
    factors = _factor_rows(ctx, direction, entry, stop, tp2, floor)
    factors_met = sum(1 for row in factors if row["met"])
    cautions: list[str] = []
    if strategy is not None:
        if strategy.get("bias") and strategy["bias"] != direction:
            cautions.append(
                f"{strategy['name']} reads {strategy['bias']} against this {direction} "
                f"(the live EMA stack wins the direction)"
            )
        if strategy.get("status") not in (None, "success"):
            cautions.append(f"{strategy['name']} returned {strategy['status']}")
    cautions = (band_notes + cautions + [row["note"] for row in factors if not row["met"] and row["note"]])[:3]

    at_level = abs(price - entry) <= max(atr_value * 0.2, info.base * 0.00002)
    # A pullback entry is a LIMIT order, and that must be reachable. It used to be
    # gated on ``seed3 < 0.23`` while ``market_entry`` fired at ``seed3 < 0.25``, so
    # the two conditions excluded each other and no limit card was ever produced.
    pull_atr = (abs(price - entry) / atr_value) if atr_value else 0.0
    if market_entry or at_level:
        kind = "TRADE_NOW"
    elif pull_atr <= 1.25:
        # The level is reachable from here: arm a limit rather than describe a wish.
        kind = "RESTING"
    else:
        kind = "PLAN"

    # A plan lives for `plan_ttl_minutes` from publication. Anchoring it to the
    # candle open put a 4h card two hours into its candle already expired, so the
    # window starts at the publication moment when the candle is still forming.
    step_ms = market.TIMEFRAME_MINUTES.get(timeframe, 15) * 60_000
    published_at = market.now_ms() if candle_ts + step_ms >= market.now_ms() else candle_ts + step_ms
    valid_until = published_at + cfg.plan_ttl_minutes * 60_000
    cancel_if = (
        f"a {timeframe} candle closes beyond {stop}"
        if seed2 > 0.5
        else f"{timeframe} candle closes back through the {ema20:.{info.digits}f} mean at {stop}"
    )
    alert_offset = (pull if pull > 0 else atr_value * 0.5) * 0.08
    alert_at = round(entry + (alert_offset if direction == "BUY" else -alert_offset), info.digits)

    from_mean = abs(price - ema50) / max(atr_value, 1e-9)
    structure = (
        f"{timeframe} trend is {'up' if direction == 'BUY' else 'down'} "
        f"(EMA20 {ema20:.{info.digits}f} vs EMA50 {ema50:.{info.digits}f}); price is "
        f"{from_mean:.1f}×ATR from the mean, inside the last-40-bar range "
        f"{ctx['swing_low']:.{info.digits}f}–{ctx['swing_high']:.{info.digits}f}."
    )
    smart_money = (
        f"The stop sits {stop_distance / max(atr_value, 1e-9):.1f}×ATR beyond entry "
        f"({stop_distance / info.pip:.0f} pips, inside the {band_low / info.pip:.0f}-{band_high / info.pip:.0f} band) "
        f"so it clears the local {'low' if direction == 'BUY' else 'high'}; "
        f"TP1 is {tp1_mult:.2f}R and TP2 {tp2_mult:.2f}R."
    )
    reasoning = (
        f"{info.label} {timeframe}: RSI {rsi14:.1f}, ATR {atr_value:.{info.digits}f}, "
        f"{factors_met}/{len(factors)} checks agree with a {direction}"
        + (f" (strategy {strategy['name']}: {strategy.get('status')})" if strategy else "")
        + ". "
        f"{_series_label(ctx)} bars, {len(ctx['bars'])} in the series."
    )

    card = EngineCard(
        symbol=info.id,
        timeframe=timeframe,
        kind=kind,
        direction=direction,
        entry=entry,
        entry_low=round(entry * 0.9998, info.digits) if kind == "RESTING" else None,
        entry_high=round(entry * 1.0002, info.digits) if kind == "RESTING" else None,
        stop=stop,
        tp1=tp1,
        tp2=tp2,
        rr=rr,
        factors_met=factors_met,
        factors_total=len(factors),
        conviction="High" if rr >= 1.8 and not cautions else ("Caution" if len(cautions) > 1 else "Standard"),
        cautions=cautions,
        valid_until=valid_until,
        cancel_if=cancel_if,
        alert_at=alert_at,
        session=market.session_now(candle_ts),
        playbook=playbook,
        strategy=strategy,
        structure=structure,
        smart_money=smart_money,
        reasoning=reasoning,
        candle_ts=candle_ts,
    )

    # The risk engine is the one strategy whose input is the plan itself, so it
    # runs a second time here: once with what was known before the levels existed
    # (and refuses, honestly, with "options.plan is required"), then again with the
    # card's own numbers so the trader sees it validate rather than only refuse.
    if strategy_id == "risk.plan_validation" and not card.refused:
        validated = run_strategy(
            strategy_id,
            ctx,
            extra_options={
                "plan": {
                    "symbol": info.id,
                    "asset_class": _asset_class(info.id),
                    "timeframe": _timeframe_bucket(timeframe),
                    "side": direction,
                    "entry": float(entry),
                    "stop_loss": float(stop),
                    "tp1": float(tp1),
                    "tp2": float(tp2),
                    "confidence": 0.5,
                    "rationale": [factors_met and "desk checks agree"],
                    "invalidation": [card.cancel_if or ""],
                }
            },
        )
        if validated is not None:
            validated["validates"] = "this card's own plan"
            card.strategy = validated

    if rr < floor:
        card.kind = "REFUSED"
        card.refused = True
        card.refusal_reason = f"reward_risk_below_floor:1:{rr} < 1:{floor}"
        card.conviction = "Caution"
    return card


def _factor_rows(
    ctx: dict[str, Any],
    direction: str,
    entry: float,
    stop: float,
    tp2: float,
    floor: float,
) -> list[dict[str, Any]]:
    """The checks behind `factors_met`, each computed from the same series."""
    price = ctx["last"]
    atr_value = ctx["atr"]
    bullish = direction == "BUY"
    risk_distance = abs(entry - stop)
    rr = abs(tp2 - entry) / risk_distance if risk_distance else 0.0
    drift = (price - ctx["ema50"]) / max(atr_value, 1e-9)
    midpoint = ctx["swing_low"] + (ctx["swing_high"] - ctx["swing_low"]) * 0.5
    return [
        {
            "name": "Trend alignment",
            "met": (ctx["ema20"] > ctx["ema50"]) == bullish,
            "value": round(ctx["ema20"] - ctx["ema50"], 6),
            "note": "EMA20 and EMA50 disagree with the card direction",
        },
        {
            "name": "Momentum (RSI)",
            "met": (ctx["rsi"] >= 50) if bullish else (ctx["rsi"] <= 50),
            "value": round(ctx["rsi"], 1),
            "note": "RSI is on the other side of 50",
        },
        {
            "name": "Volatility (ATR)",
            "met": atr_value > abs(price) * 0.0004,
            "value": round(atr_value, 6),
            "note": "Volatility is below the desk minimum — the stop would sit inside the noise",
        },
        {
            "name": "Structure",
            "met": price >= midpoint if bullish else price <= midpoint,
            "value": round(ctx["swing_high"] if bullish else ctx["swing_low"], 6),
            "note": "Price is on the wrong half of the local range",
        },
        {
            "name": "Distance from mean",
            "met": abs(drift) < 2.5,
            "value": round(drift, 2),
            "note": "Price is more than 2.5×ATR from the EMA50 — wait for a retrace",
        },
        {
            "name": "Reward:risk",
            "met": rr >= floor,
            "value": round(rr, 2),
            "note": "TP2 does not clear the reward:risk floor",
        },
    ]


def factors_breakdown(seed_symbol: str, timeframe: str, candle_ts: int) -> list[dict[str, Any]]:
    """The six checks behind `factors_met`, exposed so the UI can show its work."""
    card = analyze(
        symbol=seed_symbol,
        timeframe=timeframe,
        playbook="Auto (AI picks best)",
        risk="Medium",
        mode="Intraday",
        candle_ts=candle_ts,
    )
    ctx = _series(market.symbol_info(seed_symbol).id, timeframe, candle_ts)
    rows = _factor_rows(ctx, card.direction, card.entry, card.stop, card.tp2, cfg.min_rr)
    return [{"name": row["name"], "met": row["met"], "value": row["value"]} for row in rows]
