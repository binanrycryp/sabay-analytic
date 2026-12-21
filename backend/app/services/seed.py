"""Seed data: one demo account, the published desk record, news and the calendar.

Idempotent — running it twice does not duplicate rows. Called on startup when the
database is empty, and from `python -m app.seed` for a manual reset.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from app.core.config import settings
from app.core.db import SessionLocal, init_db
from app.core.security import hash_password, new_id, verify_password
from app.core.timeutil import floor_candle, now_ms
from app.models import (
    Alert,
    Card,
    JournalEntry,
    Referral,
    Signal,
    Trade,
    UsageDaily,
    User,
    UserSettings,
)
from app.services import grading, market
from app.services.plans import _publish_signal

log = logging.getLogger("spt.seed")

DEMO_EMAIL = "demo@desk.local"
#: The documented development password. It is public (README), so production
#: must never serve a login with it — see `demo_seed_enabled()` / `_demo_password()`.
DEMO_PASSWORD = "demo1234"
#: Stored in place of a hash to lock a login that must never succeed.
DISABLED_PASSWORD = "disabled$public-demo-password"


def demo_seed_enabled() -> bool:
    """Whether startup seeding runs: auto-off in production unless forced."""
    if settings.seed_demo is not None:
        return bool(settings.seed_demo)
    return settings.env != "prod"


def _demo_password() -> str | None:
    """The demo password, or None when it may not exist in this environment.

    In production the public default is refused: either `SPT_DEMO_PASSWORD` is
    set (private password) or the demo login is not created at all.
    """
    custom = settings.demo_password.strip()
    if custom:
        return custom
    if settings.env == "prod":
        return None
    return DEMO_PASSWORD


def lock_default_demo_login() -> None:
    """Production safety: close the public demo login if it still exists.

    The account was created with a password printed in the README. On a live
    deployment that is an open door, so when the seed is off we either rotate it
    to the operator's `SPT_DEMO_PASSWORD` or disable the password outright.
    """
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if user is None:
            return
        custom = settings.demo_password.strip()
        if custom:
            if not verify_password(custom, user.password_hash):
                user.password_hash = hash_password(custom)
                db.commit()
                log.warning("demo login rotated to SPT_DEMO_PASSWORD")
            return
        if verify_password(DEMO_PASSWORD, user.password_hash):
            user.password_hash = DISABLED_PASSWORD
            db.commit()
            log.warning(
                "demo@desk.local still used the public default password — login disabled in production. "
                "Set SPT_DEMO_PASSWORD to keep a demo login."
            )


def _ensure_user(db: DBSession) -> User | None:
    password = _demo_password()
    if password is None:
        return None
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is not None:
        # A custom SPT_DEMO_PASSWORD (re)sets the demo password on boot.
        if settings.demo_password.strip() and not verify_password(password, user.password_hash):
            user.password_hash = hash_password(password)
            db.flush()
        return user
    now = now_ms()
    user = User(
        id=new_id("usr"),
        email=DEMO_EMAIL,
        name="Rith",
        password_hash=hash_password(password),
        plan="vip",
        email_verified=True,
        created_at=now,
    )
    db.add(user)
    db.flush()  # parent first: children carry the foreign key
    db.add(UserSettings(user_id=user.id, updated_at=now, notify_plan_level=True))
    db.add(UsageDaily(user_id=user.id, day=__import__("app.core.timeutil", fromlist=["day_key"]).day_key(now)))
    db.flush()
    return user


def _ensure_content(db: DBSession) -> None:
    """News, the event calendar and market pulse are live feeds now.

    The old demo rows (hand-written headlines, scripted event leans, a stored
    per-symbol bias) are deleted on boot so nothing fabricated can be served by
    an older build or a stale database.
    """
    from sqlalchemy import delete

    from app.models import NewsEvent, NewsItem, Pulse

    db.execute(delete(Pulse))
    db.execute(delete(NewsEvent))
    db.execute(delete(NewsItem))
    db.flush()


def _ensure_record(db: DBSession, user: User) -> None:
    """Build a plausible published record: ~3 setups/day for 30 days, then graded."""
    if db.scalar(select(func.count()).select_from(Signal)):
        return

    now = now_ms()
    symbols = ["XAUUSD", "XAUUSD", "BTCUSDT", "EURUSD", "NAS100"]
    timeframes = ["5m", "15m", "15m", "1h", "4h"]
    for day in range(30, 0, -1):
        for slot, hour in enumerate((9, 15)):
            ts = now - day * 86_400_000
            opened = floor_candle(ts, "15m") + hour * 3_600_000
            if opened > now:
                continue
            symbol = symbols[(day + slot) % len(symbols)]
            timeframe = timeframes[(day * 2 + slot) % len(timeframes)]
            seed_price = market.quote(symbol, opened)
            info = market.symbol_info(symbol)
            direction = "BUY" if (day + slot) % 2 == 0 else "SELL"
            # Pullback entries, like the engine produces: price has to come to the
            # level, which is why some of these legitimately never fill.
            pull = seed_price * (0.0008 + ((day * 5 + slot * 7) % 6) / 5000)
            entry = round(seed_price - pull if direction == "BUY" else seed_price + pull, info.digits)
            risk_unit = pull * 1.9 + seed_price * 0.0006
            stop = round(entry - risk_unit if direction == "BUY" else entry + risk_unit, info.digits)
            target = round(entry + risk_unit * 1.55 if direction == "BUY" else entry - risk_unit * 1.55, info.digits)

            signal = Signal(
                id=new_id("sig"),
                card_id=None,
                user_id=None,
                symbol=symbol,
                timeframe=timeframe,
                kind="INTRADAY",
                direction=direction,
                entry=entry,
                target=target,
                stop=stop,
                conviction="High" if (day + slot) % 3 == 0 else "Standard",
                cautions_json=json.dumps([] if (day + slot) % 3 else ["High conviction setup"]),
                playbook="Trending" if slot == 0 else "Breakdown attempt",
                source="seed",
                state="pending",
                opened_at=opened,
                closed_at=None,
                r_multiple=None,
                filled=False,
            )
            db.add(signal)
            db.flush()
            grading.persist_grade(db, signal, at_ms=min(now, opened + 26 * 3_600_000))
    db.flush()


def _ensure_user_activity(db: DBSession, user: User) -> None:
    if db.scalar(select(func.count()).select_from(Trade)):
        return
    now = now_ms()
    info = market.symbol_info("XAUUSD")
    price = market.quote("XAUUSD", now)

    trades = [
        {
            "symbol": "XAUUSD",
            "side": "BUY",
            "size": 0.04,
            "entry": round(price * 0.9985, info.digits),
            "exit": None,
            "stop": round(price * 0.9935, info.digits),
            "tp1": round(price * 1.0015, info.digits),
            "tp2": round(price * 1.0035, info.digits),
            "state": "open",
            "r_multiple": 0.9,
            "origin": "terminal",
            "opened_at": now - 3 * 3_600_000,
        },
        {
            "symbol": "BTCUSDT",
            "side": "BUY",
            "size": 0.10,
            "entry": 84780.0,
            "exit": 85620.0,
            "stop": 84100.0,
            "tp1": 85000.0,
            "tp2": 85620.0,
            "state": "closed",
            "r_multiple": 1.4,
            "origin": "best_setup",
            "opened_at": now - 26 * 3_600_000,
            "closed_at": now - 22 * 3_600_000,
        },
        {
            "symbol": "XAUUSD",
            "side": "SELL",
            "size": 0.02,
            "entry": 4177.2,
            "exit": 4189.1,
            "stop": 4189.1,
            "tp1": 4155.0,
            "tp2": 4134.8,
            "state": "stopped",
            "r_multiple": -1.0,
            "origin": "terminal",
            "opened_at": now - 48 * 3_600_000,
            "closed_at": now - 45 * 3_600_000,
        },
        {
            "symbol": "NAS100",
            "side": "BUY",
            "size": 0.20,
            "entry": 21386.5,
            "exit": None,
            "stop": 21290.0,
            "tp1": 21460.0,
            "tp2": 21540.0,
            "state": "open",
            "r_multiple": None,
            "origin": "desk",
            "opened_at": now - 90 * 60_000,
        },
    ]
    for t in trades:
        db.add(Trade(id=new_id("trd"), user_id=user.id, card_id=None, note=None, **t))

    db.add(
        JournalEntry(
            id=new_id("jrn"),
            user_id=user.id,
            trade_id=None,
            symbol="XAUUSD",
            side="BUY",
            setup="Terminal PLAN → live",
            body=(
                "Waited for the alert instead of entering at the plan level early — the fill came "
                "14 minutes later and the stop was never threatened."
            ),
            created_at=now - 20 * 3_600_000,
        )
    )
    db.add(
        JournalEntry(
            id=new_id("jrn"),
            user_id=user.id,
            trade_id=None,
            symbol="XAUUSD",
            side="SELL",
            setup="Terminal TRADE NOW",
            body=(
                "Took it during a news minute. Spread was 2.4x normal and the stop went first. "
                "Skip the window next time."
            ),
            created_at=now - 45 * 3_600_000,
        )
    )

    for symbol, level, kind, state in (
        ("XAUUSD", 4150.50, "Plan level", "armed"),
        ("BTCUSDT", 86600.0, "Price", "armed"),
        ("XAUUSD", 4148.90, "Indicator marker", "triggered"),
        ("EURUSD", 1.0812, "Price", "armed"),
    ):
        db.add(
            Alert(
                id=new_id("alr"),
                user_id=user.id,
                symbol=symbol,
                kind=kind,
                level=level,
                state=state,
                card_id=None,
                created_at=now - 4 * 3_600_000,
            )
        )

    db.add(
        Referral(
            id=new_id("ref"),
            user_id=user.id,
            code="rt-desk",
            signups=19,
            created_at=now - 12 * 86_400_000,
        )
    )

    # One recent card so the dashboard and assistant have something to talk about.
    card = db.scalar(select(Card).where(Card.user_id == user.id))
    if card is None:
        candle = floor_candle(now - 15 * 60_000, "15m")
        from app.services.engine import analyze

        result = analyze(
            symbol="XAUUSD",
            timeframe="15m",
            playbook="Auto (AI picks best)",
            risk="Medium",
            mode="Intraday",
            candle_ts=candle,
        )
        card = Card(
            id=new_id("crd"),
            user_id=user.id,
            symbol=result.symbol,
            timeframe=result.timeframe,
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
            cautions_json=json.dumps(result.cautions),
            refusal_reason=result.refusal_reason,
            valid_until=result.valid_until,
            cancel_if=result.cancel_if,
            alert_at=result.alert_at,
            session=result.session,
            playbook=result.playbook,
            structure=result.structure,
            smart_money=result.smart_money,
            reasoning=result.reasoning,
            state="ARMED" if result.kind != "TRADE_NOW" else "LIVE",
            rechecks_used=0,
            source="terminal",
            candle_ts=candle,
            created_at=now - 15 * 60_000,
            updated_at=now - 15 * 60_000,
        )
        db.add(card)
        db.flush()
        if card.kind == "TRADE_NOW":
            _publish_signal(db, user, card)


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        user = _ensure_user(db)
        if user is None:
            log.warning("demo seed skipped: production needs SPT_DEMO_PASSWORD for a demo login")
            return
        _ensure_content(db)
        _ensure_record(db, user)
        _ensure_user_activity(db, user)
        db.commit()
    if settings.env == "prod":
        print(f"seeded · demo login {DEMO_EMAIL} (password from SPT_DEMO_PASSWORD)")
    else:
        print(f"seeded · demo login {DEMO_EMAIL} / {_demo_password()}")


if __name__ == "__main__":
    seed()
