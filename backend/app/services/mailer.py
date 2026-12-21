"""Transactional mail delivery (F-09, password reset, 2FA, expiry reminders).

SMTP is optional and configured only through ``SPT_SMTP_*`` environment
variables. When it is missing the desk says so instead of pretending a code was
sent — and staff can still confirm an account from the admin console.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger("spt.mailer")


def smtp_configured() -> bool:
    return bool(settings.smtp_host.strip() and (settings.smtp_from.strip() or settings.smtp_username.strip()))


def _masked(addr: str) -> str:
    local, _, domain = addr.partition("@")
    return f"{local[:2]}***@{domain}" if local else "***"


def send_text(to: str, subject: str, body: str) -> tuple[bool, str]:
    """Send one plain-text message. Returns ``(delivered, reason)``.

    ``reason`` is ``"sent"``, ``"not_configured"`` or ``"send_failed"``; it never
    contains SMTP credentials or raw exception text.
    """
    if not smtp_configured():
        log.info("mail requested for %s but SMTP is not configured", _masked(to))
        return False, "not_configured"

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from or settings.smtp_username
    message["To"] = to
    message.set_content(body)
    try:
        if settings.smtp_ssl:
            client: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=12)
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=12)
        with client:
            if settings.smtp_starttls and not settings.smtp_ssl:
                client.starttls()
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("mail to %s failed: %s", _masked(to), type(exc).__name__)
        return False, "send_failed"
    return True, "sent"


#: Subject / lead line per verification-code purpose.
_CODE_COPY = {
    "verify": (
        "Your SABAY Analytics verification code",
        "Your SABAY Analytics verification code is",
        "If you did not create this account, you can ignore this message.",
    ),
    "password_reset": (
        "Your SABAY Analytics password reset code",
        "Your SABAY Analytics password reset code is",
        "If you did not request a password reset, change your password and ignore this message.",
    ),
    "2fa": (
        "Your SABAY Analytics sign-in code",
        "Your SABAY Analytics sign-in code is",
        "If you did not try to sign in, change your password immediately.",
    ),
}


def send_code(to: str, code: str, minutes: int, purpose: str = "verify") -> tuple[bool, str]:
    """Send a 6-digit code for the chosen flow (verify / password_reset / 2fa)."""
    subject, lead, warning = _CODE_COPY.get(purpose, _CODE_COPY["verify"])
    body = f"{lead}: {code}\n\nThe code expires in {minutes} minutes. {warning}\n"
    return send_text(to, subject, body)


def send_verification_code(to: str, code: str, minutes: int) -> tuple[bool, str]:
    """Backwards-compatible wrapper for the e-mail verification flow."""
    return send_code(to, code, minutes, "verify")
