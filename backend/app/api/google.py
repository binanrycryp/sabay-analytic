"""Google sign-in routes: consent redirect, callback, and ticket exchange.

Split out from ``auth.py`` because this is the only flow that talks to a third
party and the only one that answers with redirects instead of the JSON envelope.
"""

from __future__ import annotations

import base64
import json
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.auth import _issue
from app.core.config import settings
from app.core.deps import DB, OptionalUser, client_ip, rate_limit
from app.core.errors import ApiError
from app.core.security import new_id, new_token, token_hash
from app.core.timeutil import day_key, now_ms
from app.models import GoogleIdentity, OAuthHandoff, UsageDaily, User, UserSettings
from app.schemas import GoogleExchangeIn
from app.services import google_oauth, usage
from app.services.referrals import provision_referral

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


def _pack_state(state: str, next_path: str, link_user_id: str | None = None) -> str:
    """State, return path and (for a connect-Google attempt) the signed-in user.

    A raw `a:b` value gets quoted by the cookie layer (it contains `:` and
    `/`), and the quotes then break the state comparison on the way back. A
    base64url payload is a plain token, so what is written is what is read.
    """
    payload: dict[str, object] = {"s": state, "n": next_path}
    if link_user_id:
        payload["l"] = link_user_id
    token = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return token.decode("ascii").rstrip("=")


def _unpack_state(raw: str | None) -> tuple[str, str, str | None]:
    value = (raw or "").strip().strip('"')
    if not value:
        return "", "/dashboard", None
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        # Legacy state cookies carried an `o` (origin) field; it is ignored on
        # purpose: the redirect base is always the configured frontend URL.
        link_user = data.get("l")
        return (
            str(data.get("s") or ""),
            _safe_next(data.get("n")),
            str(link_user) if isinstance(link_user, str) and link_user else None,
        )
    except Exception:
        state, _, next_path = value.partition(":")
        return state, _safe_next(next_path or None), None


def _frontend(path: str) -> str:
    """The redirect base is the configured frontend URL — never a request header.

    The Origin/Referer of the consent-start request is attacker-controlled (a
    link clicked from another site carries that site as the Referer). Trusting it
    let the post-consent redirect — which carries the one-time handoff ticket —
    be steered to an attacker's host. One configured origin, always.
    """
    return f"{settings.frontend_url.rstrip('/')}{path}"


def _fail(message: str, code: str = "google_failed") -> RedirectResponse:
    query = urlencode({"error": code, "message": message})
    redirect = RedirectResponse(f"{_frontend(settings.login_path)}?{query}", status_code=302)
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
def google_start(
    request: Request,
    next: str | None = None,
    link: bool = Query(default=False, description="connect Google to the signed-in account"),
    user: OptionalUser = None,
):
    rate_limit(_bucket, f"gstart:{client_ip(request)}", 20, 60_000)
    if not settings.google_configured:
        return _fail(
            "Google sign-in is not configured on this server yet.",
            code="google_not_configured",
        )
    link_user_id: str | None = None
    if link:
        # F-09: the only safe way to connect Google to an existing account is
        # from inside that account's own session, never by e-mail match alone.
        if user is None:
            return _fail("Sign in with your password first, then connect Google.", code="google_link_login")
        link_user_id = user.id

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
        value=_pack_state(state, _safe_next(next), link_user_id),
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
    if error:
        return _fail(
            "Google sign-in was cancelled." if error == "access_denied" else "Google could not sign you in.",
            code="google_cancelled" if error == "access_denied" else "google_failed",
        )

    stored = request.cookies.get(google_oauth.STATE_COOKIE) or ""
    stored_state, stored_next, link_user_id = _unpack_state(stored)
    if not state or not stored_state or not secrets.compare_digest(state, stored_state):
        return _fail("The sign-in link expired. Start again.", code="google_state")
    if not code:
        return _fail("Google did not return an authorization code.", code="google_failed")

    account = google_oauth.exchange_code(code)
    now = now_ms()

    identity = db.get(GoogleIdentity, account.sub)
    user: User | None = None
    if identity is not None:
        user = db.get(User, identity.user_id)
        if user is None or user.deleted_at is not None:
            db.delete(identity)
            db.flush()
            identity = None
            user = None

    if link_user_id:
        # F-09 connect flow: the (authenticated) session that started this owns
        # the link target. Google has proven control of the mailbox, so the
        # target account can be marked verified too.
        target = db.get(User, link_user_id)
        if target is None or target.deleted_at is not None:
            return _fail("That account no longer exists. Sign in again and retry.", code="google_link_failed")
        if identity is not None and identity.user_id != target.id:
            return _fail(
                "That Google account is already connected to another desk account.",
                code="google_link_taken",
            )
        if identity is None:
            db.add(
                GoogleIdentity(
                    sub=account.sub,
                    user_id=target.id,
                    email=account.email,
                    name=account.name,
                    picture=account.picture,
                    created_at=now,
                    last_login_at=now,
                )
            )
        else:
            identity.last_login_at = now
            if identity.email != account.email:
                identity.email = account.email
            if account.picture and identity.picture != account.picture:
                identity.picture = account.picture
        target.email_verified = True
        user = target
    elif user is None:
        # Link by email only when that account has PROVEN the mailbox (F-09):
        # an unverified password account could have been pre-registered by an
        # attacker with the victim's address, and linking Google to it would
        # hand the attacker password access to the victim's account.
        user = db.scalar(select(User).where(User.email == account.email, User.deleted_at.is_(None)))
        if user is not None and not user.email_verified:
            return _fail(
                "An account with this email already exists. Sign in with your password first, then connect Google.",
                code="google_link_unverified",
            )
        if user is None:
            user = User(
                id=new_id("usr"),
                email=account.email,
                name=(account.name or account.email.split("@")[0])[:120],
                password_hash=_UNUSABLE_PASSWORD,
                plan="free",
                # Google verified the mailbox before this callback ran.
                email_verified=True,
                created_at=now,
            )
            db.add(user)
            db.flush()  # parent row first: SQLite checks the FK on insert order
            db.add(UserSettings(user_id=user.id, updated_at=now))
            db.add(UsageDaily(user_id=user.id, day=day_key(now)))
            provision_referral(db, user)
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
        if account.picture and identity.picture != account.picture:
            identity.picture = account.picture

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
        f"{_frontend(settings.login_path)}?{urlencode({'handoff': ticket})}",
        status_code=302,
    )
    redirect.delete_cookie(google_oauth.STATE_COOKIE, path="/")
    return redirect


@router.post("/exchange")
def google_exchange(body: GoogleExchangeIn, request: Request, response: Response, db: DB):
    """Trade the one-time ticket for a real session on the web origin."""
    rate_limit(_bucket, f"gexch:{client_ip(request)}", 30, 60_000)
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
