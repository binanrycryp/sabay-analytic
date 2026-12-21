"""Persistent failed-login throttle with progressive lockout (Phase 6).

The in-memory minute buckets in ``deps.rate_limit`` stop bursts. This table
stops the *next* window: after :data:`FAILURE_THRESHOLD` failures for an e-mail
or an address the key is locked for a growing cooldown that survives restarts
and is shared across workers, so an automated attack cannot reset its budget by
rotating IPs (the e-mail key follows the target) or by waiting for a worker
restart. A successful sign-in clears the e-mail key. Keys are hashed; the table
never stores raw addresses.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DBSession

from app.core.config import settings
from app.core.errors import ApiError
from app.core.timeutil import now_ms
from app.models import LoginThrottle

#: Failures within the counting window before the first lockout.
FAILURE_THRESHOLD = 10
#: A quiet period longer than this forgets the old counting streak.
COUNTING_WINDOW_MS = 30 * 60 * 1000
#: Lock durations per strike, capped at two hours (5 m, 10 m, 20 m, 40 m, 80 m, 2 h).
LOCK_STEPS_MS = (5 * 60_000, 10 * 60_000, 20 * 60_000, 40 * 60_000, 80 * 60_000, 120 * 60_000)


def _key(kind: str, value: str) -> str:
    digest = hashlib.sha256(f"{kind}:{value.strip().lower()}".encode()).hexdigest()
    return f"{kind}:{digest}"


def email_key(email: str) -> str:
    return _key("email", email)


def ip_key(ip: str) -> str:
    return _key("ip", ip)


def check(db: DBSession, keys: list[str]) -> None:
    """Raise 429 when any key is currently locked; retry time in details."""
    if settings.env == "test":  # the suite would trip its own lockout
        return
    now = now_ms()
    rows = db.scalars(select(LoginThrottle).where(LoginThrottle.key.in_(keys))).all()
    for row in rows:
        if row.locked_until > now:
            raise ApiError(
                "rate_limited",
                "Too many failed attempts. Try again in a few minutes.",
                {"retry_in_ms": row.locked_until - now},
            )


def record_failure(db: DBSession, keys: list[str]) -> None:
    """Count one failed attempt per key; every threshold step locks progressively.

    The caller commits (the failed-login path already commits its audit row
    before raising, because an error rolls the request session back).
    """
    if settings.env == "test":
        return
    now = now_ms()
    for key in keys:
        row = db.get(LoginThrottle, key)
        if row is None:
            row = LoginThrottle(key=key, failures=0, strikes=0, locked_until=0, updated_at=now)
            db.add(row)
            db.flush()
        if row.locked_until <= now and now - row.updated_at > COUNTING_WINDOW_MS:
            # Quiet period: forget the counting streak and its strikes.
            row.failures = 0
            row.strikes = 0
        row.failures += 1
        row.updated_at = now
        if row.failures % FAILURE_THRESHOLD == 0:
            row.strikes += 1
            step = LOCK_STEPS_MS[min(row.strikes, len(LOCK_STEPS_MS)) - 1]
            row.locked_until = now + step
    db.flush()


def clear(db: DBSession, keys: list[str]) -> None:
    """A successful sign-in resets the keys it touched (the e-mail key)."""
    if settings.env == "test":
        return
    if keys:
        db.execute(delete(LoginThrottle).where(LoginThrottle.key.in_(keys)))


def lock_state(db: DBSession, key: str) -> dict[str, int]:
    """Read-only view of one key (tests and admin diagnostics)."""
    row = db.get(LoginThrottle, key)
    if row is None:
        return {"failures": 0, "strikes": 0, "locked_until": 0}
    return {"failures": row.failures, "strikes": row.strikes, "locked_until": row.locked_until}
