"""Quota and credit accounting.

Two rules keep this honest:

* A card that is only a PLAN costs nothing — it is not a tradeable signal.
* Every deduction happens inside the same transaction as the thing it pays for, so
  a failure can never burn a user's quota (and a success can never be free).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session as DBSession

from app.core.config import limits_for
from app.core.config import settings as cfg
from app.core.deps import usage_for
from app.core.errors import ApiError
from app.models import UsageDaily, User


@dataclass
class Snapshot:
    day: str
    signals_used: int
    signals_limit: int
    signals_left: int
    credits_used: int
    credits_limit: int
    credits_left: int
    analyzer_used: int
    analyzer_limit: int
    shots_used: int
    shots_limit: int

    def as_dict(self) -> dict:
        return {
            "day": self.day,
            "signals": {"used": self.signals_used, "limit": self.signals_limit, "left": self.signals_left},
            "credits": {"used": self.credits_used, "limit": self.credits_limit, "left": self.credits_left},
            "analyzer": {
                "used": self.analyzer_used,
                "limit": self.analyzer_limit,
                "left": max(0, self.analyzer_limit - self.analyzer_used),
            },
            "shots": {"used": self.shots_used, "limit": self.shots_limit},
        }


def snapshot(db: DBSession, user: User) -> Snapshot:
    row = usage_for(db, user)
    limits = limits_for(user)
    return Snapshot(
        day=row.day,
        signals_used=row.signals_used,
        signals_limit=limits.signals_per_day,
        signals_left=max(0, limits.signals_per_day - row.signals_used),
        credits_used=row.credits_used,
        credits_limit=limits.chat_credits_per_day,
        credits_left=max(0, limits.chat_credits_per_day - row.credits_used),
        analyzer_used=row.analyzer_used,
        analyzer_limit=limits.analyzer_per_day,
        shots_used=row.shots_used,
        shots_limit=limits.analyzer_shots_per_day,
    )


def charge_credits(db: DBSession, user: User, amount: int, reason: str) -> Snapshot:
    limits = limits_for(user)
    row = usage_for(db, user)
    if row.credits_used + amount > limits.chat_credits_per_day:
        raise ApiError(
            "quota_exceeded",
            f"Not enough AI credits for {reason}.",
            {"needed": amount, "left": max(0, limits.chat_credits_per_day - row.credits_used)},
        )
    row.credits_used += amount
    db.flush()
    return snapshot(db, user)


def consume_signal(db: DBSession, user: User, key: str | None = None) -> Snapshot:
    """Spend one of the plan's daily signals.

    ``key`` identifies the read being paid for (``symbol:timeframe:as_of``). Pressing
    Analyze twice on the same closed bar is a refresh, not a second signal, so the
    second call is free — otherwise a nervous trader would burn the day's quota
    re-reading one chart.
    """
    limits = limits_for(user)
    row = usage_for(db, user)
    if key and row.last_signal_key == key:
        return snapshot(db, user)
    if row.signals_used >= limits.signals_per_day:
        raise ApiError(
            "quota_exceeded",
            "You have reached your plan's daily signal limit.",
            {
                "limit": limits.signals_per_day,
                "used": row.signals_used,
                "reason": "signal_limit",
            },
        )
    row.signals_used += 1
    if key:
        row.last_signal_key = key
    db.flush()
    return snapshot(db, user)


#: Which config value prices each metered call.
CREDIT_KINDS: dict[str, str] = {
    "desk_analyze": "a written desk read",
    "panel": "the deep panel",
    "agent_scan": "a six-agent scan",
    "best_setup": "a best-setup scan",
    "news_read": "a news read",
    "event_read": "an event read",
    "zone_explain": "a zone read",
    "analyzer_read": "a chart read",
    "chart_snap": "a chart snap",
    "question": "a question",
    "indicator_ask": "a QRA1.0 question",
}


def spend(db: DBSession, user: User | None, kind: str) -> Snapshot | None:
    """Charge one metered call to a signed-in plan; anonymous callers are not charged.

    Anonymous traffic is throttled per IP instead (``desk_ai._allow``), so this is
    the half of the rule the plan system owns: a signed-in account can never call a
    paid model past its daily allowance, whatever route it uses.
    """
    if user is None:
        return None
    amount = int(getattr(cfg, f"credit_{kind}", 0) or 0)
    if amount <= 0:
        return snapshot(db, user)
    return charge_credits(db, user, amount, CREDIT_KINDS.get(kind, kind.replace("_", " ")))


def consume_analyzer_read(db: DBSession, user: User) -> Snapshot:
    limits = limits_for(user)
    row = usage_for(db, user)
    if limits.analyzer_per_day == 0:
        raise ApiError("forbidden", "Chart Analyzer is not included in your plan.", {"plan": user.plan})
    if row.analyzer_used >= limits.analyzer_per_day:
        raise ApiError(
            "quota_exceeded",
            "No reads left · resets midnight GMT+7",
            {"limit": limits.analyzer_per_day, "used": row.analyzer_used},
        )
    row.analyzer_used += 1
    db.flush()
    return snapshot(db, user)


def consume_screenshot(db: DBSession, user: User) -> Snapshot:
    limits = limits_for(user)
    row = usage_for(db, user)
    if row.shots_used >= limits.analyzer_shots_per_day:
        raise ApiError(
            "quota_exceeded", "Screenshot limit reached for today.", {"limit": limits.analyzer_shots_per_day}
        )
    row.shots_used += 1
    db.flush()
    return snapshot(db, user)


def reset_if_needed(row: UsageDaily, at_day: str) -> None:
    """Kept for completeness: rows are keyed by day, so no reset write is needed."""
    if row.day != at_day:
        row.day = at_day
        row.signals_used = 0
        row.credits_used = 0
        row.analyzer_used = 0
        row.shots_used = 0


def check_recheck_allowance(card_rechecks: int, limit: int) -> None:
    if card_rechecks >= limit:
        raise ApiError(
            "quota_exceeded",
            "Today's automatic re-checks are used up. Open the Terminal and run Analyze at that level.",
            {"used": card_rechecks, "limit": limit},
        )
