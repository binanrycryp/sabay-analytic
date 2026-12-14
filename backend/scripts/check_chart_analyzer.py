"""Send a real chart screenshot to the analyzer and print what came back.

    PYTHONPATH=. .venv/Scripts/python.exe scripts/check_chart_analyzer.py [image.png]
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
IMAGE = Path(sys.argv[1] if len(sys.argv) > 1 else "../homepage/shots/terminal.png")

def vip_token() -> str:
    """A throw-away account promoted to VIP (3 analyzer reads/day)."""
    import uuid

    with httpx.Client(timeout=30.0) as anon:
        email = f"an-{uuid.uuid4().hex[:8]}@desk.test"
        reg = anon.post(f"{BASE}/auth/register", json={"email": email, "name": "Analyzer", "password": "an-pass-1234"})
        token = reg.headers["set-cookie"].split("spt_session=")[1].split(";")[0]
    with httpx.Client(timeout=30.0, headers={"Cookie": f"spt_session={token}"}) as authed:
        checkout = authed.post(f"{BASE}/billing/checkout", json={"plan": "vip", "cycle": "monthly"}).json()
        authed.post(f"{BASE}/billing/confirm", json={"reference": checkout["data"]["subscription"]["reference"]})
    return token


token = vip_token()

# A Cookie header, not a cookie jar: httpx's jar does not send this domain's cookie.
with httpx.Client(timeout=180.0, headers={"Cookie": f"spt_session={token}"}) as client:

    me = client.get(f"{BASE}/me").json()["data"]
    print("plan:", me["user"]["plan"], "| analyzer left:", me["usage"]["analyzer"])

    payload = {
        "symbol": "XAUUSD",
        "timeframe": "15m",
        "filename": IMAGE.name,
        "size_bytes": IMAGE.stat().st_size,
        "platform": "TradingView",
        "image_base64": base64.b64encode(IMAGE.read_bytes()).decode(),
        "image_mime": "image/png",
    }
    print("sending", IMAGE.name, payload["size_bytes"], "bytes")
    response = client.post(f"{BASE}/chart-analyzer/analyze", json=payload)
    body = response.json()
    print("http", response.status_code)
    if not body.get("ok"):
        print("error:", json.dumps(body.get("error"), indent=2))
        raise SystemExit(1)

    data = body["data"]
    print("\nstages:", [(s["name"], s["status"]) for s in data["stages"]])
    print("resolved:", data["symbol"], data["timeframe"], "| stored:", data["screenshot_stored"])
    print("\nimage block:")
    print(json.dumps(data["image"], indent=2)[:1600])
    card = data["card"]
    print(
        "\ncard:",
        card.get("kind"),
        card.get("direction"),
        "entry", card.get("entry"),
        "stop", card.get("stop"),
        "tp1", card.get("tp1"),
        "tp2", card.get("tp2"),
        "rr", card.get("rr"),
        "| refused:", card.get("refused"),
    )
