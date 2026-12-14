"""Smoke-check the public indicators payload after the pivot/value change."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
response = client.get("/api/v1/indicators?symbol=XAUUSD&timeframe=15m&candles=120")
body = response.json()
data = body["data"]
print("status", response.status_code)
print("markers", len(data["markers"]), data["markers"][:2])
print("values", data["values"])
print("record", data["record"])
print("factors", data["factors_met"], "/", data["factors_total"])
print("price keys", sorted(data["price"].keys()) if isinstance(data["price"], dict) else data["price"])
print("usage", data["usage"])
print("read", data["read"][:90])
