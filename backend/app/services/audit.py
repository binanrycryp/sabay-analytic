"""Security audit trail (hardening pass).

Logins, failed logins, e-mail verification, admin actions and account changes
are recorded in ``audit_log`` so the owner can answer "what happened to this
account?" without guessing. Rows never contain passwords, tokens or codes.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.timeutil import now_ms
from app.models import AuditLog


def record(db: DBSession, action: str, *, user_id: str | None = None, detail: Any = None) -> None:
    """Add one audit row to the current transaction."""
    text: str | None = None
    if detail is not None:
        raw = detail if isinstance(detail, str) else json.dumps(detail, separators=(",", ":"), default=str)
        text = raw[:1000]
    db.add(AuditLog(user_id=user_id, action=action[:40], detail=text, created_at=now_ms()))


def recent(db: DBSession, limit: int = 100, user_id: str | None = None) -> list[dict[str, Any]]:
    """Newest first, optionally filtered to one account."""
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(max(1, min(limit, 500)))
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    rows = db.scalars(stmt).all()
    return [
        {"id": r.id, "user_id": r.user_id, "action": r.action, "detail": r.detail, "created_at": r.created_at}
        for r in rows
    ]
