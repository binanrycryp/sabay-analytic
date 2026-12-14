"""Settings, billing, promo, telegram and account data."""

from __future__ import annotations

import secrets

from fastapi import APIRouter
from sqlalchemy import select

from app.core.config import PLAN_LIMITS, PLAN_ORDER, limits_for, normalise_plan
from app.core.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.core.plans import plan_catalog
from app.core.security import new_id
from app.core.timeutil import now_ms
from app.models import (
    Alert,
    Card,
    ChatMessage,
    ChatThread,
    JournalEntry,
    Referral,
    Signal,
    Subscription,
    Trade,
    UserSettings,
)
from app.schemas import CheckoutIn, ConfirmPaidIn, SettingsPatch, TelegramLinkIn
from app.services import notify, usage

router = APIRouter(tags=["account"])


def _settings_dict(row: UserSettings) -> dict:
    return {
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "playbook": row.playbook,
        "risk": row.risk,
        "mode": row.mode,
        "target_range": row.target_range,
        "notifications": {
            "email": row.notify_email,
            "telegram": row.notify_telegram,
            "regime_change": row.notify_regime,
            "plan_level": row.notify_plan_level,
        },
        "telegram": {"linked": bool(row.telegram_chat_id), "linked_at": row.telegram_linked_at},
        "updated_at": row.updated_at,
    }


@router.get("/usage")
def get_usage(user: CurrentUser, db: DB):
    """What this plan has left today, plus the plan it belongs to.

    One call the desk can poll after every scan: the terminal shows the remaining
    reads and credits, and disables a button at zero before the request is sent.
    """
    limits = limits_for(user)
    plan = normalise_plan(user.plan)
    snap = usage.snapshot(db, user).as_dict()
    return {
        "ok": True,
        "data": {
            "plan": plan,
            "unlimited": limits.unlimited,
            "price": limits.price,
            "usage": snap,
            "limits": {
                "signals_per_day": limits.signals_per_day,
                "credits_per_day": limits.chat_credits_per_day,
                "analyzer_per_day": limits.analyzer_per_day,
                "analyzer_shots_per_day": limits.analyzer_shots_per_day,
                "alerts": limits.alerts,
            },
            "prices": {
                "desk_analyze": usage.CREDIT_KINDS.get("desk_analyze"),
            },
        },
    }


@router.get("/settings")
def get_settings(user: CurrentUser, db: DB):
    row = db.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id, updated_at=now_ms())
        db.add(row)
        db.flush()
    return {"ok": True, "data": {"settings": _settings_dict(row), "usage": usage.snapshot(db, user).as_dict()}}


@router.patch("/settings")
def patch_settings(body: SettingsPatch, user: CurrentUser, db: DB):
    row = db.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id, updated_at=now_ms())
        db.add(row)
    payload = body.model_dump(exclude_none=True)
    for key, value in payload.items():
        setattr(row, key, value)
    row.updated_at = now_ms()
    db.flush()
    return {"ok": True, "data": {"settings": _settings_dict(row)}}


# ── billing ────────────────────────────────────────────────────────────────


@router.get("/billing/plans")
def plans():
    """The full catalogue: four plans, real prices, real entitlements."""
    return {
        "ok": True,
        "data": {
            "plans": plan_catalog(),
            "order": list(PLAN_ORDER),
            "note": "Each payment buys one period. There is no auto-renewal.",
        },
    }


@router.post("/billing/checkout", status_code=201)
def checkout(body: CheckoutIn, user: CurrentUser, db: DB):
    if body.plan not in PLAN_LIMITS or body.plan == "free":
        raise ApiError("bad_request", "That plan cannot be bought.")
    limits = PLAN_LIMITS[body.plan]
    if body.cycle == "yearly" and body.plan == "plus":
        raise ApiError("bad_request", "Plus is monthly only.")
    amount = limits.price * (10 if body.cycle == "yearly" else 1)
    reference = f"ZQ-{int(amount)}-{secrets.token_hex(3).upper()}"
    sub = Subscription(
        id=new_id("sub"),
        user_id=user.id,
        plan=body.plan,
        cycle=body.cycle,
        amount=amount,
        reference=reference,
        state="pending",
        created_at=now_ms(),
    )
    db.add(sub)
    db.flush()
    ends_in_ms = 14 * 60_000
    return {
        "ok": True,
        "data": {
            "subscription": {
                "id": sub.id,
                "plan": sub.plan,
                "cycle": sub.cycle,
                "amount": sub.amount,
                "reference": sub.reference,
                "state": sub.state,
            },
            "qr": {
                "provider": "KHQR",
                "expires_in_ms": ends_in_ms,
                "payload": f"00020101021229{reference}5802KH",
                "note": "Scan with ABA Mobile or any bank app. Demo build: no money moves.",
            },
            "promo_applied": bool(body.promo),
        },
    }


@router.post("/billing/confirm")
def confirm_paid(body: ConfirmPaidIn, user: CurrentUser, db: DB):
    sub = db.scalar(
        select(Subscription).where(Subscription.reference == body.reference, Subscription.user_id == user.id)
    )
    if sub is None:
        raise ApiError("not_found", "Payment reference not found.")
    if sub.state == "paid":
        return {"ok": True, "data": {"subscription": {"reference": sub.reference, "state": "paid"}, "already": True}}

    now = now_ms()
    sub.state = "paid"
    sub.activated_at = now
    sub.expires_at = now + (365 if sub.cycle == "yearly" else 30) * 86_400_000
    user.plan = normalise_plan(sub.plan)
    db.flush()
    return {
        "ok": True,
        "data": {
            "subscription": {
                "reference": sub.reference,
                "plan": sub.plan,
                "state": "paid",
                "expires_at": sub.expires_at,
            },
            "plan": user.plan,
            "limits": {
                "signals_per_day": limits_for(user).signals_per_day,
                "chat_credits_per_day": limits_for(user).chat_credits_per_day,
            },
        },
    }


@router.get("/billing/current")
def current_plan(user: CurrentUser, db: DB):
    sub = db.scalar(
        select(Subscription)
        .where(Subscription.user_id == user.id, Subscription.state == "paid")
        .order_by(Subscription.activated_at.desc())
    )
    return {
        "ok": True,
        "data": {
            "plan": user.plan,
            "limits": {
                "signals_per_day": limits_for(user).signals_per_day,
                "chat_credits_per_day": limits_for(user).chat_credits_per_day,
                "alerts": limits_for(user).alerts,
                "analyzer_per_day": limits_for(user).analyzer_per_day,
            },
            "subscription": None
            if sub is None
            else {"reference": sub.reference, "cycle": sub.cycle, "expires_at": sub.expires_at},
        },
    }


# ── promo ──────────────────────────────────────────────────────────────────


@router.get("/promo")
def promo(user: CurrentUser, db: DB):
    ref = db.scalar(select(Referral).where(Referral.user_id == user.id))
    if ref is None:
        ref = Referral(
            id=new_id("ref"),
            user_id=user.id,
            code=f"{user.name.lower()[:6]}-{secrets.token_hex(2)}",
            signups=0,
            created_at=now_ms(),
        )
        db.add(ref)
        db.flush()
    return {
        "ok": True,
        "data": {
            "trial": {
                "available": user.plan == "free",
                "days": 7,
                "requires": "Open or link an Exness or Lirunex account",
            },
            "referral": {
                "code": ref.code,
                "link": f"https://sabay-analytics.app/r/{ref.code}",
                "signups": ref.signups,
                "target": 30,
                "reward_days": 30,
                "extra_signals_per_purchase": 10,
            },
        },
    }


@router.post("/promo/trial")
def start_trial(user: CurrentUser, db: DB):
    if user.plan != "free":
        raise ApiError("conflict", "The trial is for Free accounts only.", {"plan": user.plan})
    user.plan = "pro"
    now = now_ms()
    db.add(
        Subscription(
            id=new_id("sub"),
            user_id=user.id,
            plan="pro",
            cycle="trial",
            amount=0,
            reference=f"TRIAL-{secrets.token_hex(4).upper()}",
            state="paid",
            created_at=now,
            activated_at=now,
            expires_at=now + 7 * 86_400_000,
        )
    )
    db.flush()
    return {"ok": True, "data": {"plan": user.plan, "days": 7}}


@router.post("/promo/referral")
def referral_signup(user: CurrentUser, db: DB):
    ref = db.scalar(select(Referral).where(Referral.user_id == user.id))
    if ref is None:
        raise ApiError("not_found", "No referral record yet.")
    ref.signups += 1
    rewarded = False
    if ref.signups >= 30 and user.plan in ("free", "pro"):
        user.plan = "vip"
        rewarded = True
    db.flush()
    return {"ok": True, "data": {"signups": ref.signups, "target": 30, "rewarded": rewarded, "plan": user.plan}}


# ── telegram ───────────────────────────────────────────────────────────────


@router.get("/telegram")
def telegram(user: CurrentUser, db: DB):
    row = db.get(UserSettings, user.id)
    return {
        "ok": True,
        "data": {
            "linked": bool(row and row.telegram_chat_id),
            "chat_id": row.telegram_chat_id if row else None,
            "messages": [
                {
                    "kind": "Plan alert",
                    "body": "XAUUSD PLAN armed at 4,150.50 — we re-check the moment price gets there.",
                },
                {"kind": "Trade alert", "body": "XAUUSD BUY 0.04 — TP1 4,164.50 hit. Take half, move stop to entry."},
                {"kind": "Plan ended", "body": "XAUUSD PLAN cancelled — a 15m candle closed below 4,141.50."},
                {"kind": "News Signals", "body": "Lean · 4 of 5 factors · SELL — waiting for the official CPI print."},
            ],
        },
    }


@router.post("/telegram/link")
async def telegram_link(body: TelegramLinkIn, user: CurrentUser, db: DB):
    """Link a chat only after Telegram confirms the bot can see it."""
    if not notify.telegram_configured():
        raise ApiError(
            "forbidden",
            "Telegram delivery is not configured on this desk yet (no bot token).",
            {"hint": "Set SPT_TELEGRAM_BOT_TOKEN on the server; nothing was saved."},
        )
    if not body.chat_id:
        raise ApiError("bad_request", "Send the chat id you want alerts in.")
    check = await notify.verify_chat(body.chat_id)
    if not check.get("ok"):
        raise ApiError(
            "bad_request",
            f"Telegram rejected that chat: {check.get('detail')}",
            {"reason": check.get("reason")},
        )

    row = db.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id, updated_at=now_ms())
        db.add(row)
    row.telegram_chat_id = str(check["chat_id"])
    row.telegram_linked_at = now_ms()
    row.updated_at = now_ms()
    db.flush()
    return {"ok": True, "data": {"linked": True, "chat_id": row.telegram_chat_id, "title": check.get("title")}}


@router.post("/telegram/unlink")
def telegram_unlink(user: CurrentUser, db: DB):
    row = db.get(UserSettings, user.id)
    if row:
        row.telegram_chat_id = None
        row.telegram_linked_at = None
        row.updated_at = now_ms()
        db.flush()
    return {"ok": True, "data": {"linked": False}}


@router.post("/telegram/test")
async def telegram_test(user: CurrentUser, db: DB):
    row = db.get(UserSettings, user.id)
    if not row or not row.telegram_chat_id:
        raise ApiError("conflict", "Link Telegram first.")
    text = "SABAY Analytics: test message. If you can read this, alerts will arrive here."
    result = await notify.send_telegram(row.telegram_chat_id, text)
    if not result.get("delivered"):
        raise ApiError(
            "bad_request" if result.get("reason") != "transport" else "conflict",
            f"Telegram did not accept the message: {result.get('detail')}",
            {"reason": result.get("reason")},
        )
    return {
        "ok": True,
        "data": {
            "delivered": True,
            "chat_id": result.get("chat_id"),
            "message_id": result.get("message_id"),
            "message": text,
        },
    }


# ── account data ───────────────────────────────────────────────────────────


@router.get("/account/export")
def export_account(user: CurrentUser, db: DB):
    trades = db.scalars(select(Trade).where(Trade.user_id == user.id)).all()
    journal = db.scalars(select(JournalEntry).where(JournalEntry.user_id == user.id)).all()
    alerts = db.scalars(select(Alert).where(Alert.user_id == user.id)).all()
    cards = db.scalars(select(Card).where(Card.user_id == user.id)).all()
    threads = db.scalars(select(ChatThread).where(ChatThread.user_id == user.id)).all()
    thread_ids = [t.id for t in threads]
    messages = db.scalars(select(ChatMessage).where(ChatMessage.thread_id.in_(thread_ids))).all() if thread_ids else []
    return {
        "ok": True,
        "data": {
            "user": {
                "id": user.id,
                "email": user.email,
                "name": user.name,
                "plan": user.plan,
                "created_at": user.created_at,
            },
            "counts": {
                "trades": len(trades),
                "journal": len(journal),
                "alerts": len(alerts),
                "cards": len(cards),
                "messages": len(messages),
            },
            "trades": [
                {
                    "symbol": t.symbol,
                    "side": t.side,
                    "size": t.size,
                    "entry": t.entry,
                    "exit": t.exit,
                    "r": t.r_multiple,
                    "state": t.state,
                    "opened_at": t.opened_at,
                }
                for t in trades
            ],
            "journal": [
                {"symbol": j.symbol, "setup": j.setup, "body": j.body, "created_at": j.created_at} for j in journal
            ],
            "alerts": [{"symbol": a.symbol, "kind": a.kind, "level": a.level, "state": a.state} for a in alerts],
            "exported_at": now_ms(),
        },
    }


@router.delete("/account")
def delete_account(user: CurrentUser, db: DB):
    """Soft delete with a 30-day window, exactly as the guide promises."""
    user.deleted_at = now_ms()
    db.flush()
    return {
        "ok": True,
        "data": {
            "deleted": True,
            "purge_in_days": 30,
            "note": (
                "Trades already counted in the public record stay counted — they are anonymous and cannot be removed."
            ),
        },
    }


@router.post("/telegram/signal")
async def telegram_signal(user: CurrentUser, db: DB, symbol: str | None = None):
    """Push the newest published signal to the linked chat — on demand.

    The chart and the terminal both call this. It never invents a setup: with no
    published signal for the pair (or with demo rows only) it says so instead of
    sending something that the desk never published.
    """
    from app.models import Signal
    from app.services import broadcast

    stmt = select(Signal).where((Signal.source.is_(None)) | (Signal.source != "seed"))
    if symbol:
        stmt = stmt.where(Signal.symbol == symbol.upper())
    signal = db.scalars(stmt.order_by(Signal.opened_at.desc()).limit(1)).first()
    if signal is None:
        raise ApiError(
            "not_found",
            "No published signal to send yet." + (f" Nothing live on {symbol.upper()}." if symbol else ""),
            {"hint": "Run an analysis on the terminal — only published signals are delivered."},
        )
    result = await broadcast.send_signal(db, signal)
    if not result.get("delivered"):
        reason = result.get("reason")
        if reason == "no_linked_chat":
            raise ApiError("conflict", "Link a Telegram chat first.", {"reason": reason})
        raise ApiError(
            "bad_request",
            "Telegram did not accept the message.",
            {"reason": reason},
        )
    return {"ok": True, "data": {"sent": True, "chats": result.get("chats", 0), "signal_id": signal.id}}


@router.get("/account/signals")
def my_signals(user: CurrentUser, db: DB):
    rows = db.scalars(select(Signal).where(Signal.user_id == user.id).order_by(Signal.opened_at.desc()).limit(50)).all()
    return {
        "ok": True,
        "data": {
            "signals": [
                {
                    "id": s.id,
                    "symbol": s.symbol,
                    "direction": s.direction,
                    "state": s.state,
                    "r_multiple": s.r_multiple,
                    "opened_at": s.opened_at,
                }
                for s in rows
            ]
        },
    }
