"""Live check: every card's stop distance, in pips, straight from the API."""

from __future__ import annotations

import httpx

BASE = "http://127.0.0.1:8000/api/v1"

PIP = {
    "XAUUSD": 0.1,
    "BTCUSDT": 1.0,
    "ETHUSDT": 0.1,
    "EURUSD": 0.0001,
    "GBPUSD": 0.0001,
    "NAS100": 1.0,
    "USO": 0.01,
}

with httpx.Client(timeout=60.0) as client:
    login = client.post(f"{BASE}/auth/login", json={"email": "demo@desk.local", "password": "demo1234"})
    raw = login.headers.get("set-cookie", "")
    token = raw.split("spt_session=")[1].split(";")[0] if "spt_session=" in raw else ""
    client.headers["Cookie"] = f"spt_session={token}"

    for symbol, timeframe in (
        ("XAUUSD", "15m"),
        ("XAUUSD", "1h"),
        ("EURUSD", "15m"),
        ("GBPUSD", "4h"),
        ("BTCUSDT", "1h"),
        ("ETHUSDT", "15m"),
        ("NAS100", "15m"),
        ("USO", "1h"),
    ):
        response = client.post(f"{BASE}/cards/analyze", json={"symbol": symbol, "timeframe": timeframe})
        body = response.json()
        if not body.get("ok"):
            print(symbol, timeframe, "FAILED", body.get("error"))
            continue
        card = body["data"].get("card", body["data"])
        distance = abs(card["entry"] - card["stop"])
        print(
            f"{symbol:8} {timeframe:4} {card['kind']:10} {card['direction']:4} "
            f"entry={card['entry']:>10} stop={card['stop']:>10} "
            f"stop={distance:>8.4f} = {distance / PIP[symbol]:>5.0f} pips  rr={card['rr']:<5} "
            f"cached={body['data'].get('cached')}"
        )
        for caution in card.get("cautions", [])[:2]:
            print("    ·", caution)
