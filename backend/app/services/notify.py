"""Outbound notifications.

Telegram is the desk's delivery channel. It needs a bot token
(`SPT_TELEGRAM_BOT_TOKEN`); without one the desk says so instead of reporting a
delivery that never happened.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings as cfg

log = logging.getLogger("spt.notify")

API = "https://api.telegram.org"


def telegram_configured() -> bool:
    return bool(getattr(cfg, "telegram_bot_token", "").strip())


def _url(method: str) -> str:
    return f"{API}/bot{cfg.telegram_bot_token.strip()}/{method}"


async def verify_chat(chat_id: str) -> dict[str, Any]:
    """Ask Telegram whether this chat exists and the bot can see it."""
    if not telegram_configured():
        return {"ok": False, "reason": "not_configured", "detail": "Telegram is not configured on this desk."}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get(_url("getChat"), params={"chat_id": chat_id})
    except httpx.HTTPError as exc:
        return {"ok": False, "reason": "transport", "detail": type(exc).__name__}
    if response.status_code >= 400:
        return {"ok": False, "reason": "rejected", "detail": _describe(response)}
    body = response.json()
    if not body.get("ok"):
        return {"ok": False, "reason": "rejected", "detail": str(body.get("description", "Telegram rejected the chat"))}
    chat = body.get("result") or {}
    return {
        "ok": True,
        "chat_id": str(chat.get("id", chat_id)),
        "title": chat.get("title") or chat.get("username") or chat.get("first_name") or "Telegram chat",
    }


async def send_telegram(chat_id: str, text: str) -> dict[str, Any]:
    """Send one message. `delivered` is only true when Telegram accepted it."""
    if not telegram_configured():
        return {
            "delivered": False,
            "reason": "not_configured",
            "detail": "Set SPT_TELEGRAM_BOT_TOKEN and link the chat again.",
        }
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.post(
                _url("sendMessage"),
                json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            )
    except httpx.HTTPError as exc:
        return {"delivered": False, "reason": "transport", "detail": type(exc).__name__}
    if response.status_code >= 400:
        return {"delivered": False, "reason": "rejected", "detail": _describe(response)}
    body = response.json()
    if not body.get("ok"):
        return {"delivered": False, "reason": "rejected", "detail": str(body.get("description", "rejected"))}
    message = body.get("result") or {}
    return {
        "delivered": True,
        "message_id": message.get("message_id"),
        "chat_id": str((message.get("chat") or {}).get("id", chat_id)),
    }


def _describe(response: httpx.Response) -> str:
    try:
        payload = response.json()
        description = payload.get("description")
        if isinstance(description, str):
            return description[:200]
    except ValueError:
        pass
    return response.text[:200].replace("\n", " ") or f"HTTP {response.status_code}"


def card_message(card: object) -> str:
    """The alert body for one published card."""
    direction = getattr(card, "direction", "")
    return (
        f"SABAY Analytics · {getattr(card, 'symbol', '')} {getattr(card, 'timeframe', '')}\n"
        f"{getattr(card, 'kind', '')} {direction} @ {getattr(card, 'entry', '')}\n"
        f"Stop {getattr(card, 'stop', '')} · TP1 {getattr(card, 'tp1', '')} · TP2 {getattr(card, 'tp2', '')}\n"
        f"R:R {getattr(card, 'rr', '')} · cancels if {getattr(card, 'cancel_if', '')}"
    )
