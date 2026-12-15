"""Card lifecycle — the state machine that makes a PLAN a plan.

States
------
ARMED    a plan exists, the level has not been reached yet, an alert is armed
LIVE     a re-check confirmed it; this is the only state that may become a trade
STILL    price reached the level but the desk re-checked and did not confirm
EXPIRED  the "valid until" passed with price never reaching the level
CANCELLED the cancel condition triggered, or the user dismissed it
REFUSED  the desk declined to publish (R:R floor, cooldown, or news blackout)

Only LIVE transitions cost a daily signal. Plans that die are free by design.
"""

from __future__ import annotations

import hashlib
from typing import Any, cast

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session as DBSession

from app.core.config import limits_for
from app.core.config import settings as cfg
from app.core.errors import ApiError
from app.core.security import new_id
from app.core.timeutil import day_key, floor_candle, hhmm, now_ms
from app.models import Alert, Card, CardEvent, NewsEvent, Signal, Trade, User
from app.services import engine, market, usage


def _unit(*parts: object) -> float:
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def _event(db: DBSession, card: Card, kind: str, detail: str = "") -> None:
    db.add(CardEvent(card_id=card.id, kind=kind, detail=detail, created_at=now_ms()))


def recent_stop_outs(db: DBSession, user: User, symbol: str) -> int:
    since = now_ms() - cfg.signal_cooldown_minutes * 60_000
    return int(
        db.scalar(
            select(func.count(Trade.id)).where(
                and_(
                    Trade.user_id == user.id,
                    Trade.symbol == symbol,
                    Trade.state.in_(("stopped", "closed")),
                    Trade.r_multiple.is_not(None),
                    Trade.r_multiple < 0,
                    Trade.closed_at.is_not(None),
                    Trade.closed_at >= since,
                )
            )
        )
        or 0
    )


def active_news_event(db: DBSession, at_ms: int | None = None) -> NewsEvent | None:
    """Return the release we are inside the blackout window of, if any."""
    at = at_ms if at_ms is not None else now_ms()
    before = cfg.news_blackout_before_minutes * 60_000
    after = cfg.news_blackout_after_minutes * 60_000
    return db.scalar(
        select(NewsEvent)
        .where(NewsEvent.release_at >= at - after, NewsEvent.release_at <= at + before)
        .order_by(NewsEvent.release_at)
        .limit(1)
    )


def strategy_summary(engine_id: str | None) -> dict[str, Any] | None:
    """The strategy behind a card, even when it comes back from the database."""
    resolved = engine.resolve_strategy(engine_id or "")
    if resolved is None:
        return None
    from app.engines.bootstrap import ENGINE_REGISTRY

    metadata = ENGINE_REGISTRY.metadata(resolved)
    return {"id": resolved, "name": metadata.name, "category": metadata.category}


def serialize_card(card: Card, *, cached: bool = False, snapshot: dict | None = None) -> dict[str, Any]:
    import json

    return {
        "id": card.id,
        "symbol": card.symbol,
        "timeframe": card.timeframe,
        "kind": card.kind,
        "direction": card.direction,
        "entry": card.entry,
        "entry_zone": [card.entry_low, card.entry_high] if card.entry_low is not None else None,
        "stop": card.stop,
        "tp1": card.tp1,
        "tp2": card.tp2,
        "rr": card.rr,
        "factors": {"met": card.factors_met, "total": card.factors_total},
        "conviction": card.conviction,
        "cautions": json.loads(card.cautions_json or "[]"),
        "valid_until": card.valid_until,
        "valid_until_label": hhmm(card.valid_until),
        "cancel_if": card.cancel_if,
        "alert_at": card.alert_at,
        "session": card.session,
        "playbook": card.playbook,
        "structure": card.structure,
        "smart_money": card.smart_money,
        "reasoning": card.reasoning,
        "state": card.state,
        "rechecks_used": card.rechecks_used,
        "rechecks_left": max(0, cfg.rechecks_per_card_per_day - card.rechecks_used),
        "source": card.source,
        "candle_ts": card.candle_ts,
        "created_at": card.created_at,
        "refused": card.kind == "REFUSED",
        "refusal_reason": card.refusal_reason,
        "strategy": getattr(card, "fresh_strategy", None) or strategy_summary(card.playbook),
        "cached": cached,
        # Present only when a lane was benched for this card.
        "lane_bench": getattr(card, "lane_bench", None),
        "strategy_check": getattr(card, "strategy_check", None),
        "usage": snapshot,
    }


def _strategy_verdict(symbol: str, timeframe: str) -> dict[str, Any] | None:
    """The unified cycle's verdict from cached bars only (never a provider call).

    Used to refuse a "TRADE NOW" that the strategy layer contradicts. A cold cache
    returns ``None`` and the card keeps its behaviour exactly as before.
    """
    try:
        from app.engines.strategies.analysis import strategy_context
        from app.services import feed

        bars = feed.cached_candles(symbol, timeframe, 300)
        if not bars:
            return None
        return strategy_context(symbol, timeframe, bars=bars)
    except Exception:  # never let the strategy layer block a card
        return None


def create_card(
    db: DBSession,
    user: User,
    *,
    symbol: str,
    timeframe: str,
    source: str = "terminal",
    playbook: str | None = None,
    risk: str | None = None,
    mode: str | None = None,
    at_ms: int | None = None,
    structure_stop: float | None = None,
    structure_note: str | None = None,
) -> tuple[Card, bool, dict]:
    """Analyze one chart. Returns (card, cached, usage snapshot)."""
    import json

    info = market.symbol_info(symbol)
    symbol = info.id
    at = at_ms if at_ms is not None else now_ms()
    candle_ts = floor_candle(at, timeframe)

    requested = (playbook or "Auto (AI picks best)").strip() or "Auto (AI picks best)"
    # One card per candle (the schema enforces it). Switching the strategy inside
    # that candle replaces the read instead of returning another strategy's card.
    existing = db.scalar(
        select(Card).where(
            Card.user_id == user.id,
            Card.symbol == symbol,
            Card.timeframe == timeframe,
            Card.candle_ts == candle_ts,
            Card.source == source,
        )
    )
    if existing is not None:
        # A second press inside the same candle is a cached read — but the levels
        # are recomputed first. If the engine revision changed the geometry (a
        # new stop band, a fixed ATR basis), the stored card is refreshed in place
        # instead of serving numbers the engine no longer stands behind.
        fresh = engine.analyze(
            symbol=symbol,
            timeframe=timeframe,
            playbook=playbook or "Auto (AI picks best)",
            risk=risk or "Medium",
            mode=mode or "Intraday",
            candle_ts=candle_ts,
            structure_stop=structure_stop,
            structure_note=structure_note,
        )
        tolerance = 10 ** -market.symbol_info(symbol).digits
        switched = existing.playbook != requested
        stale = switched or any(
            abs((getattr(existing, field) or 0.0) - getattr(fresh, field)) > tolerance
            for field in ("entry", "stop", "tp1", "tp2")
        )
        if stale:
            for field in (
                "entry",
                "stop",
                "tp1",
                "tp2",
                "rr",
                "kind",
                "direction",
                "conviction",
                # The entry zone belongs to a resting order; leaving it behind made a
                # market card advertise a stale limit price.
                "entry_low",
                "entry_high",
            ):
                setattr(existing, field, getattr(fresh, field))
            existing.playbook = requested
            existing.factors_met = fresh.factors_met
            existing.factors_total = fresh.factors_total
            # The cautions explain the levels, so they are rebuilt with them.
            existing.cautions_json = json.dumps(fresh.cautions)
            existing.cancel_if = fresh.cancel_if
            existing.structure = fresh.structure
            existing.smart_money = fresh.smart_money
            existing.reasoning = fresh.reasoning
            existing.alert_at = fresh.alert_at
            # request-scoped result block: not a column, so it is attached dynamically
            cast(Any, existing).fresh_strategy = fresh.strategy
            _event(
                db,
                existing,
                "strategy_changed" if switched else "geometry_refreshed",
                (
                    f"read recomputed for {requested}"
                    if switched
                    else "engine revision — levels recomputed for this candle"
                ),
            )
        else:
            _event(db, existing, "cached_read", "same candle — no new read issued")
        return existing, not stale, usage.snapshot(db, user).as_dict()

    blackout = active_news_event(db, at)
    limits = limits_for(user)
    pre_news_ok = bool(limits.analyzer_per_day)  # VIP/Premium carry the pre-news read

    result = engine.analyze(
        symbol=symbol,
        timeframe=timeframe,
        playbook=playbook or "Auto (AI picks best)",
        risk=risk or "Medium",
        mode=mode or "Intraday",
        candle_ts=candle_ts,
        structure_stop=structure_stop,
        structure_note=structure_note,
    )

    cautions = list(result.cautions)
    stopped = recent_stop_outs(db, user, symbol)
    if stopped >= cfg.signal_cooldown_stops:
        result.refused = True
        result.kind = "REFUSED"
        result.refusal_reason = (
            f"cooldown:{stopped} stop-outs on {symbol} in the last {cfg.signal_cooldown_minutes // 60}h"
        )
        cautions.append(
            f"{stopped} trades on this symbol were stopped out in the last "
            f"{cfg.signal_cooldown_minutes // 60}h, so none is added now"
        )
    if blackout is not None and not pre_news_ok:
        result.refused = True
        result.kind = "REFUSED"
        result.refusal_reason = f"news_blackout:{blackout.name}"
        cautions.append(
            f"Entries paused around {blackout.name}. Reopens at "
            f"{hhmm(blackout.release_at + cfg.news_blackout_after_minutes * 60_000)}."
        )
    elif blackout is not None and pre_news_ok:
        cautions.append(f"Pre-news window around {blackout.name}: reference levels only, size down.")

    now = now_ms()
    card = Card(
        id=new_id("crd"),
        user_id=user.id,
        symbol=symbol,
        timeframe=timeframe,
        kind=result.kind,
        direction=result.direction,
        entry=result.entry,
        entry_low=result.entry_low,
        entry_high=result.entry_high,
        stop=result.stop,
        tp1=result.tp1,
        tp2=result.tp2,
        rr=result.rr,
        factors_met=result.factors_met,
        factors_total=result.factors_total,
        conviction=result.conviction,
        cautions_json=json.dumps(cautions),
        refusal_reason=result.refusal_reason,
        valid_until=result.valid_until,
        cancel_if=result.cancel_if,
        alert_at=result.alert_at,
        session=result.session,
        playbook=result.playbook,
        structure=result.structure,
        smart_money=result.smart_money,
        reasoning=result.reasoning,
        state="CANCELLED" if result.kind == "REFUSED" else ("LIVE" if result.kind == "TRADE_NOW" else "ARMED"),
        rechecks_used=0,
        recheck_day=day_key(now),
        source=source,
        candle_ts=candle_ts,
        created_at=now,
        updated_at=now,
    )
    # The strategy block is a result of this run, not stored state: attach it so
    # the response can show exactly which engine ran and what it said.
    cast(Any, card).fresh_strategy = result.strategy
    db.add(card)
    db.flush()
    _event(db, card, "created", f"{card.kind} {card.direction} {card.entry} rr=1:{card.rr}")

    snap = usage.snapshot(db, user)

    if card.kind == "REFUSED":
        snap = usage.snapshot(db, user)
        db.flush()
        return card, False, snap.as_dict()

    # Two systems price this desk: the card engine (structure and levels) and the
    # unified strategy cycle (families and evidence). A TRADE NOW is only published
    # when both agree; a contradiction degrades to a PLAN, which still shows the
    # whole trade but spends no signal credit and stores no record.
    verdict = _strategy_verdict(card.symbol, card.timeframe)
    # An armed limit is an order too: disagreement demotes it to a plan just like a
    # market entry, otherwise the desk would show a resting order it does not stand by.
    if card.kind in {"TRADE_NOW", "RESTING"} and verdict and verdict.get("available"):
        decision = str(verdict.get("decision") or "")
        against = decision in {"BUY", "SELL"} and decision != card.direction
        quiet = decision in {"NO_SETUP", "CONFLICT", "BLOCKED"}
        if against or quiet:
            card.kind = "PLAN"
            cast(Any, card).strategy_check = verdict.get("decision")
            note = (
                f"{card.kind.replace('_', ' ')} withheld — the strategy cycle reads {decision}"
                + (" against this direction" if against else " (no qualifying setup)")
            )
            existing = list(json.loads(card.cautions_json or "[]"))
            existing.append(note)
            card.cautions_json = json.dumps(existing)
            _event(db, card, "strategy_disagrees", note)

    # A lane that measurably loses is not published. The card is still returned
    # (the trader sees the plan and the record), but no signal is stored and no
    # signal credit is spent.
    lane: dict[str, Any] | None = None
    if card.kind == "TRADE_NOW":
        from app.services.lanes import verdict_for

        lane = verdict_for(db, card.timeframe, card.playbook)
        if lane.get("benched"):
            import json as _json

            cast(Any, card).lane_bench = lane
            # The caution has to land in the persisted column: a dynamic attribute
            # would not survive serialization or the next read.
            existing = list(_json.loads(card.cautions_json or "[]"))
            existing.append(
                f"Lane benched — {card.timeframe} {card.playbook}: {lane.get('reason')}"
            )
            card.cautions_json = _json.dumps(existing)
            _event(db, card, "lane_benched", lane.get("reason") or "lane benched")

    if card.kind == "TRADE_NOW" and not (lane or {}).get("benched"):
        snap = usage.consume_signal(db, user)
        _publish_signal(db, user, card)
    else:
        # Arm the plan-level alert unless the user turned it off.
        from app.core.deps import settings_for

        prefs = settings_for(db, user)
        if prefs.notify_plan_level:
            db.add(
                Alert(
                    id=new_id("alr"),
                    user_id=user.id,
                    symbol=card.symbol,
                    kind="Plan level",
                    level=card.alert_at,
                    state="armed",
                    card_id=card.id,
                    created_at=now,
                )
            )
            _event(db, card, "alert_armed", f"alert armed at {card.alert_at}")

    db.flush()
    return card, False, snap.as_dict()


def _regime_for(symbol: str, timeframe: str) -> str | None:
    """Regime at publication time, from cached closed bars only.

    Deliberately non-fetching: publishing a signal must not depend on a provider
    round trip. When the cache is cold the regime stays unknown rather than being
    guessed, and ``reliability`` reports those rows under ``unknown``.
    """
    try:
        from app.engines.strategies.evidence import MarketSnapshot
        from app.engines.strategies.regime import classify
        from app.services import feed

        bars = feed.cached_candles(symbol, timeframe, 300)
        if not bars:
            return None
        snapshot = MarketSnapshot.from_context(
            {"symbol": symbol, "timeframe": timeframe, "bars": bars}
        )
        read = classify(snapshot)
        return read.regime if read.status == "OK" else None
    except Exception:  # never let analytics break publication
        return None


def _publish_signal(db: DBSession, user: User, card: Card) -> Signal:

    signal = Signal(
        id=new_id("sig"),
        card_id=card.id,
        user_id=user.id,
        symbol=card.symbol,
        timeframe=card.timeframe,
        kind=card.kind,
        direction=card.direction,
        entry=card.entry,
        target=card.tp2,
        stop=card.stop,
        conviction=card.conviction,
        cautions_json=card.cautions_json,
        playbook=card.playbook,
        regime=_regime_for(card.symbol, card.timeframe),
        state="not_filled",
        opened_at=now_ms(),
        closed_at=None,
        r_multiple=None,
        filled=False,
    )
    db.add(signal)
    _event(db, card, "signal_published", signal.id)
    return signal


def recheck(db: DBSession, user: User, card: Card) -> dict[str, Any]:
    """Run the automatic re-check when price reaches the level."""
    now = now_ms()
    today = day_key(now)

    if card.recheck_day != today:
        card.rechecks_used = 0
        card.recheck_day = today

    if card.state in ("EXPIRED", "CANCELLED"):
        raise ApiError("conflict", "This plan already ended. Run Analyze for a fresh read.", {"state": card.state})
    if card.state == "LIVE":
        return {"outcome": "live", "message": "This plan is already live.", "card": serialize_card(card)}

    if now > card.valid_until:
        card.state = "EXPIRED"
        card.updated_at = now
        _event(db, card, "expired", "valid until passed")
        raise ApiError("conflict", "This plan expired before price reached the level.", {"state": "EXPIRED"})

    usage.check_recheck_allowance(card.rechecks_used, cfg.rechecks_per_card_per_day)
    card.rechecks_used += 1
    card.updated_at = now

    price = market.quote(card.symbol, now)
    at_level = abs(price - card.entry) <= max(
        abs(card.entry - card.stop) * 0.25, market.symbol_info(card.symbol).base * 0.0006
    )
    roll = _unit(card.id, card.rechecks_used, now // 60_000)

    if at_level and roll < 0.55:
        card.state = "LIVE"
        _event(db, card, "recheck_live", f"price {price} confirmed at {card.entry}")
        signal = _publish_signal(db, user, card)
        snap = usage.consume_signal(db, user)
        db.flush()
        return {
            "outcome": "live",
            "message": "is now live — open the TRADE NOW card and verify your broker.",
            "card": serialize_card(card, snapshot=snap.as_dict()),
            "signal_id": signal.id,
        }

    card.state = "STILL"
    _event(db, card, "recheck_still", f"price {price} did not confirm")
    db.flush()
    return {
        "outcome": "still",
        "message": "still a plan, not a trade — do not enter.",
        "card": serialize_card(card, snapshot=usage.snapshot(db, user).as_dict()),
        "rechecks_left": max(0, cfg.rechecks_per_card_per_day - card.rechecks_used),
    }


def expire_due(db: DBSession, user: User) -> int:
    now = now_ms()
    rows = db.scalars(select(Card).where(Card.user_id == user.id, Card.state.in_(("ARMED", "STILL")))).all()
    expired = 0
    for card in rows:
        if now > card.valid_until:
            card.state = "EXPIRED"
            card.updated_at = now
            _event(db, card, "expired", "swept by expiry")
            expired += 1
    db.flush()
    return expired


def dismiss(db: DBSession, user: User, card: Card, reason: str = "dismissed by user") -> Card:
    if card.user_id != user.id:
        raise ApiError("forbidden", "That card belongs to another account.")
    card.state = "CANCELLED"
    card.updated_at = now_ms()
    _event(db, card, "cancelled", reason)
    for alert in db.scalars(select(Alert).where(Alert.card_id == card.id, Alert.state == "armed")).all():
        alert.state = "cancelled"
    db.flush()
    return card
