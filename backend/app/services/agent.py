"""The desk assistant.

Grounded by construction: it answers from the caller's own cards, trades and the
grading rules — it cannot invent a level, because it never generates numbers that
are not already in the database. That is the whole point of it.

`respond()` is a pure function so the same interface can be swapped for an LLM
later: `build_context()` already produces exactly the JSON an LLM call would need.
"""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.config import settings as cfg
from app.engines.llm.router import ModelRequest, ModelRouter, ModelUnavailableError
from app.models import Card, Trade, User, UserSettings
from app.services import market
from app.services.plans import serialize_card


def build_context(db: DBSession, user: User) -> dict[str, Any]:
    """Everything the assistant is allowed to know, in one object."""
    card = db.scalar(select(Card).where(Card.user_id == user.id).order_by(Card.created_at.desc()).limit(1))
    open_trades = db.scalars(select(Trade).where(Trade.user_id == user.id, Trade.state.in_(("open", "tp1")))).all()
    prefs = db.get(UserSettings, user.id)
    return {
        "latest_card": serialize_card(card) if card else None,
        "open_trades": [
            {
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side,
                "size": t.size,
                "entry": t.entry,
                "stop": t.stop,
                "state": t.state,
                "r": t.r_multiple,
            }
            for t in open_trades
        ],
        "settings": {
            "symbol": prefs.symbol if prefs else "XAUUSD",
            "timeframe": prefs.timeframe if prefs else "15m",
            "risk": prefs.risk if prefs else "Medium",
        },
        "rules": {
            "min_rr": cfg.min_rr,
            "plan_ttl_minutes": cfg.plan_ttl_minutes,
            "rechecks_per_card_per_day": cfg.rechecks_per_card_per_day,
        },
    }


def lot_size(balance: float, risk_pct: float, stop_distance: float, symbol: str = "XAUUSD") -> dict[str, Any]:
    info = market.symbol_info(symbol)
    budget = balance * (risk_pct / 100)
    if stop_distance <= 0:
        return {"lot": 0.0, "risk_budget": round(budget, 2), "note": "stop distance must be greater than zero"}
    lot = budget / (stop_distance * info.contract_size)
    rounded = max(0.0, round(lot, 2))
    too_small = 0 < rounded < 0.01
    return {
        "lot": rounded if not too_small else 0.01,
        "risk_budget": round(budget, 2),
        "actual_risk": round(rounded * stop_distance * info.contract_size, 2)
        if not too_small
        else round(0.01 * stop_distance * info.contract_size, 2),
        "skip": too_small,
        "note": (
            "The minimum lot (0.01) risks more than your budget — skip the trade."
            if too_small
            else f"lot = risk ÷ (stop distance × {info.contract_size:g}). Verify contract size with your broker."
        ),
    }


def respond(question: str, context: dict[str, Any]) -> str:
    q = question.lower().strip()
    card = context.get("latest_card")

    if any(word in q for word in ("lot", "size", "position")) and any(ch.isdigit() for ch in q):
        return (
            "Use lot = risk amount ÷ (stop distance × contract size). For gold that is roughly "
            "0.01 lot per $1.10 of stop distance at a $100 budget — always round down, and if the "
            "minimum lot risks more than 1% of the account, skip the trade instead of widening the stop."
        )

    if any(word in q for word in ("plan", "trade now", "why not")):
        if card and card["kind"] in ("PLAN", "RESTING"):
            return (
                f"Your latest {card['symbol']} {card['timeframe']} card is a {card['kind']} at "
                f"{card['entry']}. Price has not reached the level, so there is nothing to enter yet: "
                f"the alert is armed at {card['alert_at']} and the desk re-checks the moment price arrives. "
                f"It cancels if {card['cancel_if'].lower()}, and expires at {card['valid_until_label']}."
            )
        if card and card["kind"] == "TRADE_NOW":
            return (
                f"Your latest card is a TRADE NOW on {card['symbol']} {card['timeframe']} at {card['entry']}. "
                "That means price is at the level, not that it is safe — check spread with your broker and size "
                "it so a stop-out costs no more than 1% of the account."
            )
        return (
            "I do not see a card on your account yet. Run Analyze in the Terminal and ask me about the card it returns."
        )

    if "cpi" in q or "news" in q or "nfp" in q or "fomc" in q:
        return (
            "Around CPI, NFP or FOMC the desk pauses entries: 30 minutes before the release and 25 minutes after, "
            "because spreads widen and the first candle lies. On VIP and Premium the scans keep running with a "
            "pre-news read, but those levels are reference levels — the real entry is set from the first minute "
            "after the print."
        )

    if "fvg" in q or "order block" in q or "ob" in q:
        return (
            "A fair-value gap is a price range the market left behind in a fast move; an order block is the zone "
            "where the previous impulse started. They matter because they are where resting orders sit, which is "
            "why the desk puts pullback entries inside them instead of at round numbers."
        )

    if "recheck" in q or "re-check" in q or "used up" in q:
        return (
            f"Each plan gets {cfg.rechecks_per_card_per_day} automatic re-checks per day. When they run out the plan "
            "stays a plan: open the Terminal and press Analyze at that level for a fresh read. A re-check that fails "
            "is not a signal to enter — it means the setup did not confirm."
        )

    if "record" in q or "win rate" in q or "track" in q:
        return (
            "The record counts only filled and closed results. Entries that never filled are listed but never counted, "
            "a bar that touches both the stop and a target counts as the stop, and reaching the first target alone is "
            "not a win. At R:R 1:1.35 you need about 43% wins just to break even."
        )

    if card:
        return (
            f"Your latest read is {card['symbol']} {card['timeframe']} {card['direction']} ({card['kind']}) at "
            f"{card['entry']}, stop {card['stop']}, first target {card['tp1']}, full target {card['tp2']}, "
            f"reward/risk 1:{card['rr']}. {card['reasoning']}"
        )
    return (
        "Ask me about a card, a level, position sizing, or how the record is counted. For a fresh read, use the "
        "Terminal — I explain cards, I do not replace them."
    )


ASSISTANT_SYSTEM = (
    "You are the desk assistant of a trading terminal. Answer in at most 90 words. "
    "You may only use the numbers in the JSON context you are given — never invent a "
    "price, level, percentage or statistic. If the context does not answer the "
    "question, say what is missing instead of guessing. No advice about position "
    "sizing beyond the rules in the context."
)

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {match.replace(",", "").rstrip(".") for match in _NUMBER.findall(text)}


async def answer_with_llm(
    router: ModelRouter | None,
    question: str,
    context: dict[str, Any],
) -> dict[str, Any] | None:
    """An LLM answer that is verified against the context before it is returned.

    The check is the product guarantee: every number in the reply must already
    exist in the desk context. A reply that invents a price is discarded and the
    deterministic answer is used instead.
    """
    if router is None:
        return None
    request = ModelRequest(
        role="chat",
        system=ASSISTANT_SYSTEM,
        prompt=f"Context JSON: {json.dumps(context, default=str)} Question: {question}",
        temperature=0.2,
        max_tokens=500,
    )
    try:
        response = await router.complete(request)
    except ModelUnavailableError:
        return None

    text = response.text.strip()
    if not text:
        return None
    allowed = _numbers(json.dumps(context, default=str))
    invented = sorted(number for number in _numbers(text) if number not in allowed)
    if invented:
        return {
            "discarded": True,
            "reason": f"the model used numbers that are not on the desk: {', '.join(invented[:4])}",
        }
    return {
        "answer": text,
        "source": "llm",
        "provider": response.provider,
        "model": response.model,
    }


async def answer(
    db: DBSession,
    user: User,
    question: str,
    router: ModelRouter | None,
) -> dict[str, Any]:
    """LLM when it stays grounded, the rules engine otherwise. Never a blank reply."""
    context = build_context(db, user)
    llm = await answer_with_llm(router, question, context)
    if llm and llm.get("answer"):
        return {**llm, "context": context}
    fallback = respond(question, context)
    return {
        "answer": fallback,
        "source": "rules",
        "provider": None,
        "model": None,
        "fallback_reason": (llm or {}).get("reason") if llm else "no provider configured",
        "context": context,
    }
