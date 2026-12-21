"""Cloudflare Turnstile verification (optional, dormant without keys).

Turnstile is a free, no-puzzle CAPTCHA alternative. When ``SPT_TURNSTILE_SITE_KEY``
and ``SPT_TURNSTILE_SECRET`` are both set, the login/signup/reset forms show the
widget and the public auth endpoints require a valid token. With either missing
the whole feature is off — local dev, tests and the API work as before.

On a Cloudflare network failure the check fails open (a warning is logged) so an
outage on Cloudflare's side cannot lock everyone out of the desk; an explicit
"token is not valid" answer still blocks.
"""

from __future__ import annotations

import logging

import httpx

from app.core.config import settings

log = logging.getLogger("spt.turnstile")

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def configured() -> bool:
    """Turnstile is on only when both the public site key and secret are set."""
    return bool(settings.turnstile_site_key.strip() and settings.turnstile_secret.strip())


def public_config() -> dict[str, object]:
    """What the login page needs to render the widget (never the secret)."""
    on = configured()
    return {"configured": on, "site_key": settings.turnstile_site_key.strip() if on else ""}


def verify_token(token: str, remote_ip: str | None = None) -> tuple[bool, str]:
    """Check one token against Cloudflare.

    Returns ``(allowed, reason)`` where reason is ``ok``, ``missing``,
    ``rejected`` or ``unavailable`` (network failure — allowed, fail open).
    """
    token = (token or "").strip()
    if not token:
        return False, "missing"
    data = {"secret": settings.turnstile_secret.strip(), "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    try:
        response = httpx.post(VERIFY_URL, data=data, timeout=8.0)
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("turnstile verification unavailable: %s", type(exc).__name__)
        return True, "unavailable"
    if isinstance(payload, dict) and bool(payload.get("success")):
        return True, "ok"
    return False, "rejected"
