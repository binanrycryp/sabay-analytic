"""Staff-granted plans that reached their end date, and their 3-day reminder.

``limits_for`` already refuses an expired plan — that is the enforcement, and it is
instant. The sweep performs the *visible* part: the account's stored plan becomes
``free`` and the stale date is cleared, so the admin console, the trader's own
profile and every listing agree with what the quota layer already enforces.

A second sweep reminds traders three days before a granted plan ends: e-mail when
SMTP is configured, and Telegram when the account has linked a chat. The reminder
is stamped per expiry date (``plan_reminded_at``) so it is sent once; changing the
expiry date clears the stamp.

Runs hourly inside the API's lifespan, next to the alert and broadcast loops.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.timeutil import now_ms
from app.models import User
from app.services import mailer, notify

log = logging.getLogger("spt.plan_expiry")

INTERVAL_SECONDS = 3_600
REMIND_WITHIN_MS = 3 * 86_400_000


def sweep_expired(db) -> int:
    """Downgrade every expired staff grant to Free. Returns how many changed."""
    now = now_ms()
    rows = db.scalars(
        select(User).where(User.deleted_at.is_(None), User.plan != "free", User.plan_expires_at < now)
    ).all()
    for user in rows:
        user.plan = "free"
        user.plan_expires_at = None
    if rows:
        db.commit()
    return len(rows)


def reminders_due(db) -> list[User]:
    """Granted plans ending within three days that have not been reminded yet."""
    now = now_ms()
    return list(
        db.scalars(
            select(User).where(
                User.deleted_at.is_(None),
                User.plan != "free",
                User.plan_expires_at.is_not(None),
                User.plan_expires_at > now,
                User.plan_expires_at <= now + REMIND_WITHIN_MS,
                User.plan_reminded_at.is_(None),
            )
        ).all()
    )


def _reminder_text(user: User) -> str:
    end = user.plan_expires_at or now_ms()
    days = max(1, math.ceil((end - now_ms()) / 86_400_000))
    day_word = "day" if days == 1 else "days"
    return (
        f"Your SABAY Analytics {user.plan.title()} plan ends in {days} {day_word}. "
        "After that the account drops back to the Free limits. Talk to desk staff "
        "if you want it extended."
    )


def _reminder_subject(user: User) -> str:
    return f"Your SABAY Analytics {user.plan.title()} plan ends soon"


async def sweep_reminders(db) -> int:
    """Send the once-per-expiry reminder (e-mail and/or Telegram). Returns sent."""
    rows = reminders_due(db)
    if not rows:
        return 0
    sent = 0
    for user in rows:
        text = _reminder_text(user)
        delivered = False
        if mailer.smtp_configured():
            ok, _ = mailer.send_text(user.email, _reminder_subject(user), text)
            delivered = delivered or ok
        prefs = user.settings
        if (
            prefs is not None
            and prefs.telegram_chat_id
            and prefs.notify_telegram
            and notify.telegram_configured()
        ):
            result = await notify.send_telegram(prefs.telegram_chat_id, text)
            delivered = delivered or bool(result.get("delivered"))
        if delivered:
            user.plan_reminded_at = now_ms()
            sent += 1
    if sent:
        db.commit()
    return sent


async def run_forever(stop: asyncio.Event) -> None:
    """Sweep once at startup, then hourly until the API shuts down."""
    while not stop.is_set():
        try:
            with SessionLocal() as db:
                changed = sweep_expired(db)
            if changed:
                log.info("plan expiry sweep: %d grant(s) downgraded to free", changed)
        except Exception:
            log.exception("plan expiry sweep failed")
        try:
            with SessionLocal() as db:
                reminded = await sweep_reminders(db)
            if reminded:
                log.info("plan expiry reminder: %d trader(s) notified", reminded)
        except Exception:
            log.exception("plan expiry reminder failed")
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=INTERVAL_SECONDS)
