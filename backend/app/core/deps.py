"""Request-scoped dependencies: the caller, their plan limits, and their usage row."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session as DBSession

from app.core.config import PLAN_LIMITS, PlanLimits, settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import token_hash
from app.core.timeutil import day_key, now_ms
from app.models import AuthSession, UsageDaily, User, UserSettings

DB = Annotated[DBSession, Depends(get_db)]


def _token_from(request: Request, authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return request.cookies.get(settings.cookie_name)


def load_user(db: DBSession, token: str | None) -> User | None:
    if not token:
        return None
    row = db.get(AuthSession, token_hash(token))
    if row is None or row.expires_at <= now_ms():
        return None
    user = db.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        return None
    return user


async def optional_user(
    db: DB,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> User | None:
    return load_user(db, _token_from(request, authorization))


async def current_user(
    db: DB,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    user = load_user(db, _token_from(request, authorization))
    if user is None:
        raise ApiError("unauthorized", "Sign in to use the desk.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]


def limits_for_user(user: User) -> PlanLimits:
    return PLAN_LIMITS.get(user.plan, PLAN_LIMITS["free"])


def usage_for(db: DBSession, user: User, at_ms: int | None = None) -> UsageDaily:
    """Get-or-create today's counter row. Idempotent, so every call site can ask."""
    day = day_key(at_ms)
    row = db.get(UsageDaily, {"user_id": user.id, "day": day})
    if row is None:
        row = UsageDaily(user_id=user.id, day=day)
        db.add(row)
        db.flush()
    return row


def settings_for(db: DBSession, user: User) -> UserSettings:
    row = db.get(UserSettings, user.id)
    if row is None:
        row = UserSettings(user_id=user.id, updated_at=now_ms())
        db.add(row)
        db.flush()
    return row


def rate_limit(bucket: dict[str, tuple[int, int]], key: str, limit: int, window_ms: int) -> None:
    """Tiny fixed-window limiter. Process-local by design: this app is one process."""
    if settings.env == "test":  # the suite would trip its own limiter
        return
    now = now_ms()
    count, reset_at = bucket.get(key, (0, now + window_ms))
    if now >= reset_at:
        bucket[key] = (1, now + window_ms)
        return
    if count >= limit:
        raise ApiError("rate_limited", "Too many requests — slow down for a moment.", {"retry_in_ms": reset_at - now})
    bucket[key] = (count + 1, reset_at)
