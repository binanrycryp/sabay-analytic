"""Telegram delivery: the desk never reports a message it did not send."""

from __future__ import annotations

from app.api import account as account_api
from app.services import notify


def test_linking_without_a_bot_token_is_refused(client, account, monkeypatch):
    monkeypatch.setattr(notify, "telegram_configured", lambda: False)
    response = client.post("/api/v1/telegram/link", json={"chat_id": "123456"})
    assert response.status_code == 403
    assert "not configured" in response.json()["error"]["message"].lower()

    settings = client.get("/api/v1/settings").json()["data"]["settings"]
    assert settings["telegram"]["linked"] is False


def test_linking_a_chat_telegram_rejects_is_refused(client, account, monkeypatch):
    monkeypatch.setattr(notify, "telegram_configured", lambda: True)

    async def rejected(chat_id: str):
        return {"ok": False, "reason": "rejected", "detail": "chat not found"}

    monkeypatch.setattr(notify, "verify_chat", rejected)
    response = client.post("/api/v1/telegram/link", json={"chat_id": "999"})
    assert response.status_code == 400
    assert "chat not found" in response.json()["error"]["message"]


def test_linking_a_confirmed_chat_is_saved(client, account, monkeypatch):
    monkeypatch.setattr(notify, "telegram_configured", lambda: True)

    async def confirmed(chat_id: str):
        return {"ok": True, "chat_id": "42", "title": "Desk test"}

    monkeypatch.setattr(notify, "verify_chat", confirmed)
    response = client.post("/api/v1/telegram/link", json={"chat_id": "42"})
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {"linked": True, "chat_id": "42", "title": "Desk test"}


def test_a_failed_send_is_reported_as_a_failure(client, account, monkeypatch):
    monkeypatch.setattr(notify, "telegram_configured", lambda: True)

    async def confirmed(chat_id: str):
        return {"ok": True, "chat_id": "42", "title": "Desk test"}

    monkeypatch.setattr(notify, "verify_chat", confirmed)
    client.post("/api/v1/telegram/link", json={"chat_id": "42"})

    async def undelivered(chat_id: str, text: str):
        return {"delivered": False, "reason": "not_configured", "detail": "no token"}

    monkeypatch.setattr(notify, "send_telegram", undelivered)
    response = client.post("/api/v1/telegram/test")
    assert response.status_code != 200
    assert response.json()["ok"] is False


def test_a_real_delivery_is_reported(client, account, monkeypatch):
    monkeypatch.setattr(notify, "telegram_configured", lambda: True)

    async def confirmed(chat_id: str):
        return {"ok": True, "chat_id": "42", "title": "Desk test"}

    async def delivered(chat_id: str, text: str):
        return {"delivered": True, "chat_id": chat_id, "message_id": 7}

    monkeypatch.setattr(notify, "verify_chat", confirmed)
    monkeypatch.setattr(notify, "send_telegram", delivered)
    client.post("/api/v1/telegram/link", json={"chat_id": "42"})
    response = client.post("/api/v1/telegram/test")
    assert response.status_code == 200, response.text
    assert response.json()["data"]["delivered"] is True
    assert response.json()["data"]["message_id"] == 7


def test_card_message_carries_the_levels():
    class Card:
        symbol = "XAUUSD"
        timeframe = "15m"
        kind = "TRADE_NOW"
        direction = "BUY"
        entry = 3801.5
        stop = 3790.2
        tp1 = 3819.0
        tp2 = 3828.0
        rr = 2.1
        cancel_if = "a 15m candle closes beyond 3790.20"

    text = notify.card_message(Card())
    assert "XAUUSD" in text and "3790.2" in text and "3828.0" in text


def test_account_module_exposes_the_test_endpoint():
    assert account_api.telegram_test is not None


def test_an_armed_alert_fires_when_price_reaches_the_level(client, account):
    from app.services import market

    price = market.quote("XAUUSD", None)
    client.post("/api/v1/alerts", json={"symbol": "XAUUSD", "kind": "Price", "level": round(price, 2)})
    listed = client.get("/api/v1/alerts").json()["data"]["alerts"]
    assert listed[0]["state"] == "fired"
    assert listed[0]["fired_at"]


def test_an_alert_far_from_price_stays_armed(client, account):
    client.post("/api/v1/alerts", json={"symbol": "XAUUSD", "kind": "Price", "level": 1.5})
    listed = client.get("/api/v1/alerts").json()["data"]["alerts"]
    assert listed[0]["state"] == "armed"


def test_the_sweep_reports_what_fired(client, account):
    from app.services import alerts, market

    price = market.quote("XAUUSD", None)
    client.post("/api/v1/alerts", json={"symbol": "XAUUSD", "kind": "Price", "level": round(price, 2)})
    events = alerts.sweep()
    assert any(event["symbol"] == "XAUUSD" for event in events)
