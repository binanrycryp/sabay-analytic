"""Google sign-in routes: consent redirect, callback, and ticket exchange.

Split out from ``auth.py`` because this is the only flow that talks to a third
party and the only one that answers with redirects instead of the JSON envelope.
"""

from __future__ import annotations

import base64
import json
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.auth import _issue
from app.core.config import settings
from app.core.deps import DB, rate_limit
from app.core.errors import ApiError
from app.core.security import new_id, new_token, token_hash
from app.core.timeutil import day_key, now_ms
from app.models import GoogleIdentity, OAuthHandoff, UsageDaily, User, UserSettings
from app.schemas import GoogleExchangeIn
from app.services import google_oauth, usage

router = APIRouter(prefix="/auth/google", tags=["auth"])

_bucket: dict[str, tuple[int, int]] = {}

# An account created through Google has no password. The stored value is a
# valid-shaped scrypt salt/key pair with a scheme prefix `verify_password`
# rejects, so the row can never be signed into with a typed password.
_UNUSABLE_PASSWORD = "google-oauth$no-password-set"


def _safe_next(value: str | None) -> str:
    """Only allow same-site absolute paths; never a URL or protocol-relative hop."""
    if not value or not value.startswith("/") or value.startswith("//"):
        return "/dashboard"
    return value[:200]


def _pack_state(state: str, next_path: str, origin: str | None) -> str:
    """State, return path and origin in one cookie-safe token.

    A raw `a:b:c` value gets quoted by the cookie layer (it contains `:` and
    `/`), and the quotes then break the state comparison on the way back. A
    base64url payload is a plain token, so what is written is what is read.
    """
    payload = json.dumps({"s": state, "n": next_path, "o": origin or ""}, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def _unpack_state(raw: str | None) -> tuple[str, str, str | None]:
    value = (raw or "").strip().strip('"')
    if not value:
        return "", "/dashboard", None
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        origin = data.get("o") or None
        if origin and not (origin.startswith("http://") or origin.startswith("https://")):
            origin = None
        return str(data.get("s") or ""), _safe_next(data.get("n")), origin
    except Exception:
        # legacy `state:next` cookies still resolve, they just carry no origin
        state, _, next_path = value.partition(":")
        return state, _safe_next(next_path or None), None


def _origin_of(request: Request | None) -> str | None:
    """The browser's own origin, when it is a sane http(s) URL.

    The app is served on whatever port the developer or a preview host picks, so
    the post-consent redirect cannot be hard-coded. Only the origin that opened
    the flow is ever used, and only after Google has verified the user.
    """
    if request is None:
        return None
    candidate = request.headers.get("origin")
    if not candidate:
        referer = request.headers.get("referer") or ""
        if referer:
            parts = referer.split("/")
            candidate = "/".join(parts[:3]) if len(parts) >= 3 else None
    if not candidate:
        return None
    candidate = candidate.rstrip("/")
    if not (candidate.startswith("http://") or candidate.startswith("https://")):
        return None
    return candidate[:200]


def _stored_origin(request: Request) -> str | None:
    """Where this attempt started, from the state cookie (never the referer)."""
    _state, _next, origin = _unpack_state(request.cookies.get(google_oauth.STATE_COOKIE))
    return origin


def _frontend(path: str, origin: str | None = None) -> str:
    base = (origin or settings.frontend_url).rstrip("/")
    return f"{base}{path}"


def _fail(message: str, code: str = "google_failed", origin: str | None = None) -> RedirectResponse:
    query = urlencode({"error": code, "message": message})
    redirect = RedirectResponse(f"{_frontend(settings.login_path, origin)}?{query}", status_code=302)
    redirect.delete_cookie(google_oauth.STATE_COOKIE, path="/")
    return redirect


@router.get("/status")
def google_status():
    return {
        "ok": True,
        "data": {
            "configured": settings.google_configured,
            "redirect_uri": settings.google_callback_url if settings.google_configured else None,
        },
    }


@router.get("/start")
def google_start(request: Request, next: str | None = None):
    rate_limit(_bucket, f"gstart:{request.client.host if request.client else 'local'}", 20, 60_000)
    origin = _origin_of(request)
    if not settings.google_configured:
        return _fail(
            "Google sign-in is not configured on this server yet.",
            code="google_not_configured",
            origin=origin,
        )

    state = new_token()
    redirect = RedirectResponse(google_oauth.consent_url(state), status_code=302)
    # The state cookie is the CSRF anchor for the callback. SameSite=Lax is
    # enough because the callback is a top-level GET navigation from Google.
    # Path "/": the web app proxies this route from /api/desk/auth/google/start
    # on its own origin, so a cookie scoped to /api/v1/auth/google/ would be
    # stored under a path that no browser request ever visits — the callback
    # would arrive without it and every sign-in would fail the state check.
    # Scoping it to the whole site is still safe: the value is random, HttpOnly,
    # SameSite=Lax and lives for ten minutes.
    redirect.set_cookie(
        key=google_oauth.STATE_COOKIE,
        value=_pack_state(state, _safe_next(next), origin),
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return redirect


@router.get("/callback")
def google_callback(
    request: Request,
    db: DB,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    origin = _stored_origin(request)
    if error:
        return _fail(
            "Google sign-in was cancelled." if error == "access_denied" else "Google could not sign you in.",
            code="google_cancelled" if error == "access_denied" else "google_failed",
            origin=origin,
        )

    stored = request.cookies.get(google_oauth.STATE_COOKIE) or ""
    stored_state, stored_next, stored_origin = _unpack_state(stored)
    origin = stored_origin or _origin_of(request) or _stored_origin(request)
    if not state or not stored_state or not secrets.compare_digest(state, stored_state):
        return _fail("The sign-in link expired. Start again.", code="google_state", origin=origin)
    if not code:
        return _fail("Google did not return an authorization code.", code="google_failed", origin=origin)

    account = google_oauth.exchange_code(code)
    now = now_ms()

    identity = db.get(GoogleIdentity, account.sub)
    if identity is not None:
        user = db.get(User, identity.user_id)
        if user is None or user.deleted_at is not None:
            db.delete(identity)
            db.flush()
            user = None
    else:
        user = None

    if user is None:
        # Link by verified email when the trader already has a password account,
        # otherwise open a fresh Free account on their behalf.
        user = db.scalar(select(User).where(User.email == account.email, User.deleted_at.is_(None)))
        if user is None:
            user = User(
                id=new_id("usr"),
                email=account.email,
                name=(account.name or account.email.split("@")[0])[:120],
                password_hash=_UNUSABLE_PASSWORD,
                plan="free",
                email_verified=True,
                created_at=now,
            )
            db.add(user)
            db.flush()  # parent row first: SQLite checks the FK on insert order
            db.add(UserSettings(user_id=user.id, updated_at=now))
            db.add(UsageDaily(user_id=user.id, day=day_key(now)))
            db.flush()

        db.add(
            GoogleIdentity(
                sub=account.sub,
                user_id=user.id,
                email=account.email,
                name=account.name,
                picture=account.picture,
                created_at=now,
                last_login_at=now,
            )
        )
    else:
        assert identity is not None  # the branch above guarantees a row
        identity.last_login_at = now
        if identity.email != account.email:
            identity.email = account.email

    ticket = new_token()
    db.add(
        OAuthHandoff(
            token_hash=token_hash(ticket),
            user_id=user.id,
            next_path=_safe_next(stored_next),
            created_at=now,
            expires_at=now + settings.oauth_handoff_seconds * 1000,
        )
    )
    db.commit()

    redirect = RedirectResponse(
        f"{_frontend(settings.login_path, origin)}?{urlencode({'handoff': ticket})}",
        status_code=302,
    )
    redirect.delete_cookie(google_oauth.STATE_COOKIE, path="/")
    return redirect


@router.post("/exchange")
def google_exchange(body: GoogleExchangeIn, request: Request, response: Response, db: DB):
    """Trade the one-time ticket for a real session on the web origin."""
    rate_limit(_bucket, f"gexch:{request.client.host if request.client else 'local'}", 30, 60_000)
    row = db.get(OAuthHandoff, token_hash(body.handoff))
    now = now_ms()
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise ApiError("unauthorized", "That sign-in link has expired. Try again.")
    user = db.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        raise ApiError("unauthorized", "That account is no longer available.")

    row.used_at = now
    # `_issue` mints the session and sets the HttpOnly cookie on this response,
    # so the browser receives it from the web origin, not from the API host.
    out = _issue(response, db, user, request)
    return {
        "ok": True,
        "data": {
            "user": out.model_dump(),
            "usage": usage.snapshot(db, user).as_dict(),
            "next": row.next_path,
        },
    }
