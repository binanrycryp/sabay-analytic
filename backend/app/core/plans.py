"""Plan entitlements — one place that answers "may this user open that page?".

The limits in ``config.PLAN_LIMITS`` say how much a plan may do; this module says
which surfaces it may open at all. Both the API and the web app read the same
answer, so a locked dashboard can never be reached by typing its URL.
"""

from __future__ import annotations

from typing import Any

from app.core.config import (
    FEATURE_PLANS,
    PLAN_FEATURES,
    PLAN_LIMITS,
    PLAN_ORDER,
    normalise_plan,
)
from app.core.errors import ApiError

FEATURES: tuple[str, ...] = tuple(FEATURE_PLANS)


def plan_of(target: Any) -> str:
    return normalise_plan(getattr(target, "plan", target))


def plan_allows(plan: object, feature: str) -> bool:
    """Unknown features stay open; only listed gates are enforced."""
    allowed = FEATURE_PLANS.get(feature)
    if allowed is None:
        return True
    return plan_of(plan) in allowed


def features_for(plan: object) -> list[str]:
    return [feature for feature in FEATURES if plan_allows(plan, feature)]


def upgrade_options(feature: str) -> list[str]:
    """Plans that unlock a feature, cheapest first — what the lock screen offers."""
    allowed = set(FEATURE_PLANS.get(feature, ()))
    return [plan for plan in PLAN_ORDER if plan in allowed]


def feature_label(feature: str) -> str:
    return {
        "chart_analyzer": "the chart analyzer",
        "signals": "the signals dashboard",
        "news": "the news desk",
        "backtest": "the backtest lab",
    }.get(feature, feature.replace("_", " "))


def require_feature(user: object, feature: str) -> None:
    """Raise a 402 the web app turns into a lock screen with an upgrade path."""
    if plan_allows(user, feature):
        return
    plan = plan_of(user)
    raise ApiError(
        "quota_exceeded",
        f"Your {PLAN_FEATURES.get(plan, {}).get('name', plan)} plan does not include {feature_label(feature)}.",
        {
            "reason": "plan_locked",
            "feature": feature,
            "plan": plan,
            "upgrade": upgrade_options(feature),
        },
    )


def require_feature_optional(user: object | None, feature: str) -> None:
    """Anonymous callers are not a free pass: those surfaces need an account."""
    if user is None:
        raise ApiError("unauthorized", "Sign in to open this dashboard.")
    require_feature(user, feature)


def plan_catalog() -> list[dict[str, Any]]:
    """The full catalogue the pricing page and /billing/plans both render."""
    out: list[dict[str, Any]] = []
    for plan in PLAN_ORDER:
        limits = PLAN_LIMITS[plan]
        copy = PLAN_FEATURES[plan]
        out.append(
            {
                "id": plan,
                "name": copy["name"],
                "label": copy["label"],
                "tagline": copy["tagline"],
                "price": limits.price,
                "yearly": round(limits.price * 10, 2) if limits.price else None,
                "signals_per_day": limits.signals_per_day,
                "chat_credits_per_day": limits.chat_credits_per_day,
                "alerts": limits.alerts,
                "analyzer_per_day": limits.analyzer_per_day,
                "unlimited": limits.unlimited,
                "features": [feature for feature in FEATURES if plan_allows(plan, feature)],
                "highlights": copy["highlights"],
            }
        )
    return out
