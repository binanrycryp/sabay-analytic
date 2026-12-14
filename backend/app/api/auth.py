"""Auth, session and usage endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.core.config import normalise_plan, settings
from app.core.deps import DB, CurrentUser, rate_limit, usage_for
from app.core.errors import ApiError
from app.core.plans import features_for
from app.core.security import hash_password, new_id, new_token, session_expiry_ms, token_hash, verify_password
from app.core.timeutil import day_key, now_ms
from app.models import AuthSession, UsageDaily, User, UserSettings
from app.schemas import LoginIn, RegisterIn, UsageOut, UserOut
from app.services import usage

router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(tags=["auth"])

_bucket: dict[str, tuple[int, int]] = {}


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        plan=user.plan,
        email_verified=user.email_verified,
    )


def _issue(response: Response, db, user: User, request: Request) -> UserOut:
    token = new_token()
    db.add(
        AuthSession(
            token_hash=token_hash(token),
            user_id=user.id,
            created_at=now_ms(),
            expires_at=session_expiry_ms(),
            user_agent=(request.headers.get("user-agent") or "")[:200] or None,
        )
    )
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_days * 86_400,
        path="/",
    )
    return _user_out(user)


@router.post("/register", status_code=201)
def register(body: RegisterIn, response: Response, request: Request, db: DB):
    rate_limit(_bucket, f"register:{request.client.host if request.client else 'local'}", 10, 60_000)
    email = str(body.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise ApiError("conflict", "That email is already registered.")
    now = now_ms()
    user = User(
        id=new_id("usr"),
        email=email,
        name=body.name.strip() or email.split("@")[0],
        password_hash=hash_password(body.password),
        plan="free",
        email_verified=True,
        created_at=now,
    )
    db.add(user)
    db.flush()  # the parent row must exist before its 1:1 children (SQLite FK order)
    db.add(UserSettings(user_id=user.id, updated_at=now))
    db.add(UsageDaily(user_id=user.id, day=day_key(now)))
    db.flush()
    return {
        "ok": True,
        "data": {"user": _issue(response, db, user, request), "usage": usage.snapshot(db, user).as_dict()},
    }


@router.post("/login")
def login(body: LoginIn, response: Response, request: Request, db: DB):
    rate_limit(_bucket, f"login:{request.client.host if request.client else 'local'}", 20, 60_000)
    email = str(body.email).lower()
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    if user is None or not verify_password(body.password, user.password_hash):
        raise ApiError("unauthorized", "Email or password is incorrect.")
    return {
        "ok": True,
        "data": {"user": _issue(response, db, user, request), "usage": usage.snapshot(db, user).as_dict()},
    }


@router.post("/logout")
def logout(request: Request, response: Response, db: DB):
    token = request.cookies.get(settings.cookie_name)
    if token:
        row = db.get(AuthSession, token_hash(token))
        if row:
            db.delete(row)
    response.delete_cookie(settings.cookie_name, path="/")
    return {"ok": True, "data": {"signed_out": True}}


@me_router.get("/me")
def me(user: CurrentUser, db: DB):
    usage_for(db, user)  # ensure today's row exists
    plan = normalise_plan(user.plan)
    return {
        "ok": True,
        "data": {
            "user": _user_out(user),
            "usage": usage.snapshot(db, user).as_dict(),
            "plan": {
                "id": plan,
                "features": features_for(plan),
                "is_admin": bool(getattr(user, "is_admin", False)),
            },
        },
    }


@me_router.get("/me/usage", response_model=None)
def my_usage(user: CurrentUser, db: DB) -> dict:
    snap = usage.snapshot(db, user)
    return {"ok": True, "data": UsageOut(**snap.as_dict()).model_dump()}
