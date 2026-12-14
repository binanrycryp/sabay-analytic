"""Minimal Google OAuth 2.0 "Sign in with Google" client.

The flow is the server-side authorization-code flow, which keeps the client
secret off the browser and needs no JavaScript SDK:

1. ``/auth/google/start`` mints a random ``state``, stores it in a short-lived
   HttpOnly cookie and redirects to Google's consent screen.
2. Google redirects back to ``/auth/google/callback`` with ``code`` + ``state``.
3. The code is exchanged for an ``id_token`` server-to-server over TLS.
4. The ``id_token`` payload is read to identify the account.

Why the payload is trusted without checking the signature: the token never
travelled through the browser. It arrived on a direct HTTPS response from
``oauth2.googleapis.com``, so the transport already authenticates it — Google
documents this exception for the code flow. Nothing here is decoded from a URL
parameter or a cookie.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.core.errors import ApiError

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
SCOPES = "openid email profile"
STATE_COOKIE = "spt_oauth_state"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)


@dataclass(slots=True)
class GoogleAccount:
    sub: str
    email: str
    email_verified: bool
    name: str | None
    picture: str | None


def consent_url(state: str) -> str:
    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_callback_url,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            # `select_account` lets a trader who is signed into a personal
            # mailbox still pick their work address instead of being silently
            # bounced into whichever session the browser already has.
            "prompt": "select_account",
            "access_type": "online",
            "include_granted_scopes": "true",
        }
    )
    return f"{AUTH_ENDPOINT}?{query}"


def _decode_id_token(id_token: str) -> dict:
    parts = id_token.split(".")
    if len(parts) < 2:
        raise ApiError("unauthorized", "Google returned a malformed identity token.")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(payload.encode("utf-8")))
    except (ValueError, json.JSONDecodeError) as exc:  # pragma: no cover - defensive
        raise ApiError("unauthorized", "Google returned an unreadable identity token.") from exc


def exchange_code(code: str) -> GoogleAccount:
    """Trade the authorization code for the caller's Google identity."""
    if not settings.google_configured:
        raise ApiError(
            "bad_request",
            "Google sign-in is not configured on this server yet.",
        )
    try:
        response = httpx.post(
            TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_callback_url,
                "grant_type": "authorization_code",
            },
            headers={"accept": "application/json"},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise ApiError("internal", "Google could not be reached. Try again in a moment.") from exc

    if response.status_code != 200:
        detail = (response.text or "")[:300]
        raise ApiError("unauthorized", "Google rejected the sign-in attempt.", {"google": detail})

    body = response.json()
    id_token = body.get("id_token")
    if not id_token:
        raise ApiError("unauthorized", "Google did not return an identity token.")

    claims = _decode_id_token(id_token)
    sub = claims.get("sub")
    email = claims.get("email")
    if not sub or not email:
        raise ApiError("unauthorized", "Google did not share an email address for this account.")

    # `aud` must be our client; a token minted for another app must never sign
    # someone in here. `iss` is checked too in case Google's edge changes.
    if claims.get("aud") != settings.google_client_id:
        raise ApiError("unauthorized", "That identity token was issued for another application.")
    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ApiError("unauthorized", "That identity token has an unexpected issuer.")

    email_verified = claims.get("email_verified") in (True, "true")
    if not email_verified:
        raise ApiError(
            "forbidden",
            "Your Google email is not verified yet. Verify it with Google, then try again.",
        )

    return GoogleAccount(
        sub=str(sub),
        email=str(email).lower(),
        email_verified=True,
        name=(claims.get("name") or None),
        picture=(claims.get("picture") or None),
    )
