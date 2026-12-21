"""Desk admin: who is on which plan, and moving them between plans.

Guarded by ``User.is_admin`` rather than by plan, so a paying Premium customer
never inherits staff powers. Every mutation is written to the response so the
console can show exactly what changed.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.core.config import PLAN_LIMITS, PLAN_ORDER, limits_for, normalise_plan
from app.core.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.core.plans import plan_catalog
from app.core.timeutil import day_key, now_ms
from app.models import Card, Subscription, UsageDaily, User
from app.schemas import AdminUserPatch
from app.services import audit

router = APIRouter(prefix="/admin", tags=["admin"])


def admin_user(user: CurrentUser) -> User:
    if not getattr(user, "is_admin", False):
        raise ApiError("forbidden", "Desk staff only.")
    return user


AdminUser = Annotated[User, Depends(admin_user)]


def _user_row(user: User, usage: UsageDaily | None) -> dict:
    plan = normalise_plan(user.plan)
    limits = limits_for(plan)
    expired = bool(
        user.plan_expires_at is not None and plan != "free" and user.plan_expires_at < now_ms()
    )
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "plan": plan,
        "plan_expires_at": user.plan_expires_at,
        "plan_expired": expired,
        "is_admin": bool(user.is_admin),
        "email_verified": bool(user.email_verified),
        "two_factor_enabled": bool(getattr(user, "two_factor_enabled", False)),
        "created_at": user.created_at,
        "usage": {
            "signals": usage.signals_used if usage else 0,
            "signals_limit": limits.signals_per_day,
            "analyzer": usage.analyzer_used if usage else 0,
            "analyzer_limit": limits.analyzer_per_day,
            "chat": usage.credits_used if usage else 0,
            "chat_limit": limits.chat_credits_per_day,
        },
    }


@router.get("/overview")
def overview(admin: AdminUser, db: DB):
    by_plan = dict.fromkeys(PLAN_ORDER, 0)
    for plan, count in db.execute(
        select(User.plan, func.count(User.id)).where(User.deleted_at.is_(None)).group_by(User.plan)
    ):
        by_plan[normalise_plan(plan)] = by_plan.get(normalise_plan(plan), 0) + int(count)

    today = day_key(now_ms())
    signals_today = int(
        db.scalar(select(func.coalesce(func.sum(UsageDaily.signals_used), 0)).where(UsageDaily.day == today)) or 0
    )
    cards_today = int(
        db.scalar(select(func.count(Card.id)).where(Card.created_at >= now_ms() - 86_400_000)) or 0
    )
    paid = db.scalars(select(Subscription).where(Subscription.state == "paid")).all()
    revenue = sum(sub.amount for sub in paid)
    week_ago = now_ms() - 7 * 86_400_000
    new_traders = int(
        db.scalar(select(func.count(User.id)).where(User.deleted_at.is_(None), User.created_at >= week_ago)) or 0
    )
    expiring_soon = int(
        db.scalar(
            select(func.count(User.id)).where(
                User.deleted_at.is_(None),
                User.plan != "free",
                User.plan_expires_at.is_not(None),
                User.plan_expires_at >= now_ms(),
                User.plan_expires_at < now_ms() + 7 * 86_400_000,
            )
        )
        or 0
    )
    active_today = int(
        db.scalar(
            select(func.count(UsageDaily.user_id)).where(
                UsageDaily.day == today,
                or_(UsageDaily.signals_used > 0, UsageDaily.credits_used > 0, UsageDaily.analyzer_used > 0),
            )
        )
        or 0
    )
    return {
        "ok": True,
        "data": {
            "users": sum(by_plan.values()),
            "by_plan": by_plan,
            "signals_today": signals_today,
            "cards_24h": cards_today,
            "paid_subscriptions": len(paid),
            "revenue_total": round(revenue, 2),
            "new_traders_7d": new_traders,
            "expiring_soon_7d": expiring_soon,
            "active_today": active_today,
            "plans": plan_catalog(),
            "limits": {
                plan: {
                    "signals_per_day": limits.signals_per_day,
                    "analyzer_per_day": limits.analyzer_per_day,
                    "price": limits.price,
                }
                for plan, limits in PLAN_LIMITS.items()
            },
        },
    }


@router.get("/users")
def list_users(
    admin: AdminUser,
    db: DB,
    q: str | None = Query(default=None, max_length=120),
    plan: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    query = select(User).where(User.deleted_at.is_(None))
    if q:
        needle = f"%{q.strip().lower()}%"
        query = query.where(or_(func.lower(User.email).like(needle), func.lower(User.name).like(needle)))
    if plan and plan in PLAN_LIMITS:
        query = query.where(User.plan.in_(tuple({plan, *([k for k, v in {"vip": "premium"}.items() if v == plan])})))
    total = int(db.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = db.scalars(query.order_by(User.created_at.desc()).limit(limit).offset(offset)).all()

    today = day_key(now_ms())
    usage_rows = {
        row.user_id: row
        for row in db.scalars(
            select(UsageDaily).where(UsageDaily.day == today, UsageDaily.user_id.in_([u.id for u in rows]))
        ).all()
    }
    return {
        "ok": True,
        "data": {
            "total": total,
            "users": [_user_row(user, usage_rows.get(user.id)) for user in rows],
            "offset": offset,
            "limit": limit,
        },
    }


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: AdminUserPatch, admin: AdminUser, db: DB):
    target = db.get(User, user_id)
    if target is None or target.deleted_at is not None:
        raise ApiError("not_found", "No such trader.")

    changed: dict[str, object] = {}
    if body.plan is not None:
        plan = normalise_plan(body.plan)
        if plan != body.plan and body.plan not in PLAN_LIMITS:
            raise ApiError("bad_request", "Unknown plan.")
        target.plan = plan
        changed["plan"] = plan
    if body.is_admin is not None:
        if target.id == admin.id and not body.is_admin:
            raise ApiError("conflict", "You cannot remove your own admin access.")
        target.is_admin = bool(body.is_admin)
        changed["is_admin"] = bool(body.is_admin)
    if body.email_verified is not None:
        # F-09: staff confirm a mailbox out of band when no SMTP relay is set up.
        target.email_verified = bool(body.email_verified)
        changed["email_verified"] = bool(body.email_verified)
    # The expiry has unset-vs-null semantics, same as the profile avatar: absent
    # means "leave it", null means "no expiry", a duration means "from today".
    if body.plan_expires_at is not None or "plan_expires_at" in body.model_fields_set:
        if body.plan_expires_at is None:
            target.plan_expires_at = None
            changed["plan_expires_at"] = None
        else:
            if target.plan == "free":
                raise ApiError("bad_request", "Set a paid plan before giving it an expiry.")
            target.plan_expires_at = body.plan_expires_at
            changed["plan_expires_at"] = body.plan_expires_at
    elif body.plan_expires_days is not None:
        if target.plan == "free":
            raise ApiError("bad_request", "Set a paid plan before giving it an expiry.")
        target.plan_expires_at = now_ms() + body.plan_expires_days * 86_400_000
        changed["plan_expires_at"] = target.plan_expires_at
    if body.plan == "free":
        # A free plan has nothing to expire; a stale date would read as a bug.
        target.plan_expires_at = None
    if "plan_expires_at" in changed:
        # A new expiry date deserves its own 3-day reminder.
        target.plan_reminded_at = None
    if not changed:
        raise ApiError("bad_request", "Nothing to change.")

    audit.record(db, "admin_user_patch", user_id=admin.id, detail={"target": target.id, "changed": changed})
    db.flush()
    today = day_key(now_ms())
    usage_row = db.get(UsageDaily, {"user_id": target.id, "day": today})
    return {"ok": True, "data": {"user": _user_row(target, usage_row), "changed": changed}}


@router.get("/audit")
def audit_events(
    admin: AdminUser,
    db: DB,
    limit: int = Query(default=100, ge=1, le=500),
    user_id: str | None = Query(default=None, max_length=32),
):
    """Recent security events: logins, verification, admin changes (staff only)."""
    return {"ok": True, "data": {"events": audit.recent(db, limit=limit, user_id=user_id)}}


@router.get("/plans")
def plans(admin: AdminUser):
    return {"ok": True, "data": {"plans": plan_catalog(), "order": list(PLAN_ORDER)}}

@router.get("/users/export")
def export_users_csv(admin: AdminUser, db: DB):
    """The book of traders as CSV: one row per account, plan and expiry included.

    Staff ask for this constantly ("who did we grant what?"), and answering it in
    the console row by row is not an answer.
    """
    import csv
    import io

    from fastapi.responses import StreamingResponse

    def _cell(value: object) -> object:
        # F-12: a name like "=HYPERLINK(...)" is a spreadsheet formula when staff
        # open the export in Excel. Prefix anything formula-like so it stays text.
        if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + value
        return value

    rows = db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.created_at)).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["email", "name", "plan", "plan_expires_at", "is_admin", "created_at", "email_verified"])
    for user in rows:
        writer.writerow(
            [
                _cell(user.email),
                _cell(user.name),
                normalise_plan(user.plan),
                user.plan_expires_at or "",
                "yes" if user.is_admin else "no",
                user.created_at,
                "yes" if user.email_verified else "no",
            ]
        )
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="sabay-traders.csv"'},
    )
