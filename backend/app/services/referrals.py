"""Referral codes (F-02, F-11).

A code is provisioned once per account, from a POST context only: registering
creates it, and ``POST /promo/code`` covers accounts that predate that rule.
``GET /promo`` never writes anything.
"""

from __future__ import annotations

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.errors import ApiError
from app.core.security import new_id
from app.core.timeutil import now_ms
from app.models import Referral, User


def provision_referral(db: DBSession, user: User) -> Referral:
    """Return this account's referral row, creating it if missing."""
    existing = db.scalar(select(Referral).where(Referral.user_id == user.id))
    if existing is not None:
        return existing
    slug = "".join(ch for ch in (user.name or "").lower() if ch.isalnum())[:6] or "desk"
    for _ in range(8):
        code = f"{slug}-{secrets.token_hex(3)}"
        if db.scalar(select(Referral).where(Referral.code == code)) is not None:
            continue
        ref = Referral(id=new_id("ref"), user_id=user.id, code=code, signups=0, created_at=now_ms())
        db.add(ref)
        db.flush()
        return ref
    raise ApiError("conflict", "Could not create a referral code. Try again.")
