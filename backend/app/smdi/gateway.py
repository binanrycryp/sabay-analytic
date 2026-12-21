"""HTTP + WebSocket gateway for the market data layer.

The gateway is a thin projection of :class:`MarketDataService`:

* REST for discovery, status, history and snapshots.
* One WebSocket per browser tab that speaks ``SUBSCRIBE`` / ``UNSUBSCRIBE`` /
  ``PING`` / ``PONG`` and receives normalized ``tick``, ``candle_update``,
  ``candle_closed``, ``feed_status`` and ``error`` messages.

Authorization reuses the desk's session cookie. Anonymous access is possible only
when ``SPT_SMDI_ALLOW_ANON=1`` is set explicitly — the default is closed.

Every connection owns a bounded outbound queue; a tab that stops reading loses
old messages instead of growing the server's memory.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.smdi.catalog import CatalogError, MappingUnavailable, UnknownInstrument
from app.smdi.registry import ProviderRegistry
from app.smdi.schemas import AssetClass, DataStatus, Timeframe, epoch_ms
from app.smdi.service import MarketDataService, build_default_service

log = logging.getLogger("smdi.gateway")

router = APIRouter(prefix="/market-data", tags=["market-data"])

MAX_SUBSCRIPTIONS = 12
CLIENT_QUEUE = 256
HEARTBEAT_SECONDS = 25.0

_service: MarketDataService | None = None


def get_service() -> MarketDataService:
    """Process-wide service. Built lazily so importing the app stays cheap."""
    global _service
    if _service is None:
        _service = build_default_service()
    return _service


def set_service(service: MarketDataService | None) -> None:
    """Test hook: replace the singleton."""
    global _service
    _service = service


def _registry(service: MarketDataService) -> ProviderRegistry:
    assert service.registry is not None
    return service.registry


def _provider_error(exc: Exception) -> JSONResponse:
    """Name the failure and, when known, how long to wait."""
    detail = str(exc).strip() or type(exc).__name__
    payload: dict[str, object] = {"code": "provider_unavailable", "message": detail}
    retry_after = getattr(exc, "retry_after_seconds", None)
    if retry_after:
        payload["retry_after_seconds"] = round(float(retry_after), 1)
    payload["error_class"] = type(exc).__name__
    return JSONResponse(status_code=503, content={"ok": False, "error": payload})


def _error(code: str, message: str, status: int = 400) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"ok": False, "error": {"code": code, "message": message}},
    )


# ── REST ─────────────────────────────────────────────────────────────────────


@router.get("/instruments")
def instruments(service: MarketDataService = Depends(get_service)) -> dict[str, Any]:
    return {"ok": True, "data": {"instruments": service.catalog.describe()}}


@router.get("/providers")
def providers(service: MarketDataService = Depends(get_service)) -> dict[str, Any]:
    return {
        "ok": True,
        "data": {
            "providers": [entry.describe() for entry in _registry(service).all()],
            "registered": _registry(service).ids(),
        },
    }


@router.get("/status")
def status(service: MarketDataService = Depends(get_service)) -> dict[str, Any]:
    payload = service.status().to_wire()
    payload["bus"]["subscribers"] = service.bus.stats.subscribers
    return {"ok": True, "data": payload}


@router.get("/symbols/{symbol}")
def symbol_detail(symbol: str, service: MarketDataService = Depends(get_service)) -> Any:
    instrument = service.catalog.get(symbol)
    if instrument is None:
        return _error("unknown_instrument", f"unknown instrument {symbol}", 404)
    return {
        "ok": True,
        "data": {
            "instrument": instrument.describe(),
            "providers": _registry(service).capabilities_for(symbol),
        },
    }


@router.get("/candles")
async def candles(
    symbol: str = Query(...),
    timeframe: str = Query("15m"),
    limit: int = Query(300, ge=20, le=1000),
    provider: str | None = Query(None),
    service: MarketDataService = Depends(get_service),
) -> Any:
    try:
        tf = Timeframe(timeframe)
    except ValueError:
        return _error("bad_timeframe", f"unsupported timeframe {timeframe!r}")
    try:
        result = await service.candles(symbol, tf, limit=limit, provider_id=provider)
    except UnknownInstrument as exc:
        return _error("unknown_instrument", str(exc), 404)
    except MappingUnavailable as exc:
        return _error("no_provider", str(exc), 409)
    except Exception as exc:  # provider errors surface as a 503, never as fake data
        log.info("market-data candles failed for %s %s: %s", symbol, timeframe, exc)
        return _provider_error(exc)
    return {"ok": True, "data": result.to_wire()}


@router.get("/snapshot")
def snapshot(
    symbols: str = Query(..., description="comma-separated canonical symbols"),
    timeframe: str = Query("1m"),
    service: MarketDataService = Depends(get_service),
) -> Any:
    wanted = [s.strip() for s in symbols.split(",") if s.strip()]
    if not wanted:
        return _error("bad_request", "at least one symbol is required")
    try:
        tf = Timeframe(timeframe)
    except ValueError:
        return _error("bad_timeframe", f"unsupported timeframe {timeframe!r}")
    rows: list[dict[str, Any]] = []
    for item in service.snapshot(wanted, timeframe=tf):
        rows.append(
            {
                "symbol": item.symbol,
                "provider": item.provider,
                "asset_class": item.asset_class.value,
                "status": item.status.value,
                "entitlement": service.catalog.mapping_for(item.symbol, item.provider).entitlement.value,
                "candle": item.candle.to_chart() if item.candle else None,
            }
        )
    return {"ok": True, "data": {"timeframe": tf.value, "snapshots": rows}}


@router.get("/quotes")
async def quotes(
    symbols: str = Query(..., description="comma-separated canonical symbols"),
    timeframe: str = Query("1m"),
    service: MarketDataService = Depends(get_service),
) -> Any:
    """Price per symbol, taken from the newest closed bar, never synthesised.

    A symbol with no reachable provider comes back with ``price: null`` and the
    reason — the caller must render that as missing, not as zero.
    """
    wanted = [part.strip().upper() for part in symbols.split(",") if part.strip()]
    if not wanted:
        return _error("bad_request", "at least one symbol is required")
    try:
        tf = Timeframe(timeframe)
    except ValueError:
        return _error("bad_timeframe", f"unsupported timeframe {timeframe!r}")

    rows: list[dict[str, Any]] = []
    for symbol in wanted:
        instrument = service.catalog.get(symbol)
        if instrument is None:
            rows.append(
                {
                    "symbol": symbol,
                    "price": None,
                    "ts": None,
                    "provider": None,
                    "status": DataStatus.UNAVAILABLE.value,
                    "entitlement": None,
                    "stream": None,
                    "detail": "unknown instrument",
                }
            )
            continue
        try:
            result = await service.candles(symbol, tf, limit=2)
        except UnknownInstrument as exc:
            rows.append(_missing_row(symbol, str(exc)))
            continue
        except Exception as exc:  # no enabled provider, missing mapping, provider down
            rows.append(
                {
                    "symbol": symbol,
                    "price": None,
                    "ts": None,
                    "provider": None,
                    "status": DataStatus.UNAVAILABLE.value,
                    "entitlement": None,
                    "stream": None,
                    "detail": str(exc),
                    "providers": list(instrument.providers()),
                }
            )
            continue
        if not result.candles:
            rows.append(_missing_row(symbol, "the provider returned no closed bars"))
            continue
        newest = result.candles[-1]
        rows.append(
            {
                "symbol": symbol,
                "price": float(newest.close),
                "ts": epoch_ms(newest.open_time),
                "provider": result.provider,
                "status": result.status.value,
                "entitlement": result.entitlement.value,
                "stream": result.stream_status.value,
                "timeframe": tf.value,
                "detail": result.notes[0] if result.notes else None,
            }
        )
    return {"ok": True, "data": {"timeframe": tf.value, "quotes": rows}}


def _missing_row(symbol: str, detail: str) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "price": None,
        "ts": None,
        "provider": None,
        "status": DataStatus.UNAVAILABLE.value,
        "entitlement": None,
        "stream": None,
        "detail": detail,
    }


@router.post("/analysis")
async def analysis(
    body: dict[str, Any],
    service: MarketDataService = Depends(get_service),
) -> Any:
    """Analyse a symbol using **this** module's bars.

    The predictor cannot be fed a different market than the chart: the caller
    does not send candles at all. The SMDI → engines contract conversion lives in
    `smdi.bridge`, and provenance travels back with the outcome.
    """
    symbol = str(body.get("symbol", "")).upper()
    timeframe = str(body.get("timeframe", "15m"))
    limit = int(body.get("limit", 300))
    if not symbol:
        return _error("bad_request", "symbol is required")
    if limit < 50 or limit > 1000:
        return _error("bad_request", "limit must be between 50 and 1000")
    if service.catalog.get(symbol) is None:
        return _error("unknown_instrument", f"unknown instrument {symbol}", 404)

    try:
        tf = Timeframe(timeframe)
    except ValueError:
        return _error("bad_timeframe", f"unsupported timeframe {timeframe!r}")

    try:
        result = await service.candles(symbol, tf, limit=limit)
    except Exception as exc:
        log.info("market-data analysis could not read bars for %s: %s", symbol, exc)
        return _error("provider_unavailable", str(exc), 503)

    from app.smdi.bridge import BridgeError, analysis_payload

    try:
        payload = analysis_payload(result.candles, digits=2)
    except BridgeError as exc:
        return _error("bad_request", str(exc))

    from app.api.engines import orchestrator  # local import: avoids an import cycle
    from app.engines.llm.agents import AnalysisRequest

    try:
        request = AnalysisRequest(
            symbol=payload["symbol"],
            asset_class=payload["asset_class"],
            timeframe=payload["timeframe"],
            candles=payload["candles"],
            # Optional: only a caller that really has broker specs sends one.
            contract=body.get("contract"),
            options=body.get("options") or {},
        )
    except Exception as exc:
        return _error("bad_request", f"candles did not fit the engine contract: {exc}")

    outcome = await orchestrator.analyze(request)
    return {
        "ok": True,
        "data": {
            "outcome": outcome.model_dump(mode="json"),
            "provenance": {
                "symbol": symbol,
                "timeframe": tf.value,
                "provider": result.provider,
                "status": result.status.value,
                "entitlement": result.entitlement.value,
                "stream": result.stream_status.value,
                "bars": len(result.candles),
                "first_bar": epoch_ms(result.candles[0].open_time) if result.candles else None,
                "last_bar": epoch_ms(result.candles[-1].open_time) if result.candles else None,
                "gaps": len(result.gaps),
            },
        },
    }


@router.get("/health")
def health(service: MarketDataService = Depends(get_service)) -> dict[str, Any]:
    statuses = [entry.provider.get_provider_status() for entry in _registry(service).all()]
    worst = DataStatus.LIVE
    order = [
        DataStatus.UNAVAILABLE,
        DataStatus.OFFLINE,
        DataStatus.STALE,
        DataStatus.PARTIAL,
        DataStatus.DELAYED,
        DataStatus.LIVE,
    ]
    for state in statuses:
        if order.index(state.status) < order.index(worst):
            worst = state.status
    return {
        "ok": True,
        "data": {
            "status": worst.value,
            "providers": [s.to_wire() for s in statuses],
            "started": service.status().started,
        },
    }


# ── WebSocket ───────────────────────────────────────────────────────────────


def _allow_anon() -> bool:
    if os.getenv("SPT_SMDI_ALLOW_ANON") is not None:
        return os.getenv("SPT_SMDI_ALLOW_ANON", "0") in {"1", "true", "yes"}
    return settings.smdi_allow_anon


def _resolve_user(ws: WebSocket) -> str | None:
    """Session cookie (or ``?token=``) → user id, using the desk's own sessions."""
    token = ws.cookies.get(settings.cookie_name) or ws.query_params.get("token")
    if not token:
        return None
    try:
        from app.core.db import SessionLocal
        from app.core.deps import load_user

        with SessionLocal() as session:
            user = load_user(session, token)
            return user.id if user is not None else None
    except Exception as exc:  # pragma: no cover - defensive
        log.info("market-data ws auth failed: %s", exc)
        return None


class _Client:
    """Per-connection subscription set and outbound queue."""

    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self.subscriptions: set[tuple[str, str]] = set()
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=CLIENT_QUEUE)
        self.dropped = 0

    def send(self, message: dict[str, Any]) -> None:
        if self.queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self.queue.get_nowait()
            self.dropped += 1
        with contextlib.suppress(asyncio.QueueFull):
            self.queue.put_nowait(message)

    def wants(self, message: dict[str, Any]) -> bool:
        kind = message.get("type")
        if kind in {"feed_status", "error"}:
            return True
        symbol = message.get("symbol")
        if symbol is None:
            return False
        frame = message.get("timeframe")
        if frame is None:  # ticks belong to every subscription of that symbol
            return any(sym == symbol for sym, _ in self.subscriptions)
        return (symbol, frame) in self.subscriptions


def _origin_allowed(origin: str | None) -> bool:
    """Browser WebSocket handshakes must come from our own front-end.

    Non-browser clients send no Origin header and are checked by the session
    requirement instead. This blocks a hostile page from opening an
    authenticated socket with a visitor's cookies even if cookie policy changes.
    """
    if not origin:
        return True
    allowed = set(settings.cors_list)
    front = settings.frontend_url.rstrip("/")
    if front:
        allowed.add(front)
    return origin.rstrip("/") in allowed


@router.websocket("/ws")
async def market_data_ws(websocket: WebSocket) -> None:
    if not _origin_allowed(websocket.headers.get("origin")):
        await websocket.close(code=4403, reason="origin not allowed")
        return
    service = get_service()
    user_id = _resolve_user(websocket)
    if user_id is None and not _allow_anon():
        await websocket.close(code=4401, reason="authentication required")
        return

    await websocket.accept()
    client = _Client(websocket)
    bus_queue = service.bus.subscribe(maxsize=CLIENT_QUEUE)
    await websocket.send_json(
        {
            "type": "feed_status",
            "status": DataStatus.OFFLINE.value,
            "detail": "connected; send SUBSCRIBE to start",
            "limits": {"max_subscriptions": MAX_SUBSCRIPTIONS},
        }
    )

    async def reader() -> None:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                client.send({"type": "error", "code": "bad_json", "message": "payload must be JSON"})
                continue
            await _handle_client_message(client, message, service)

    async def writer() -> None:
        while True:
            outbound = await client.queue.get()
            await websocket.send_json(outbound)

    async def bus_pump() -> None:
        while True:
            message = await bus_queue.get()
            if client.wants(message):
                client.send(message)

    tasks = [
        asyncio.create_task(reader(), name="smdi-ws-reader"),
        asyncio.create_task(writer(), name="smdi-ws-writer"),
        asyncio.create_task(bus_pump(), name="smdi-ws-bus"),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        # Teardown must never raise. When a client vanishes or the server shuts
        # down, this coroutine is cancelled as well and the cancellation lands
        # on the `await` below; the CancelledError then escaped the handler and
        # surfaced in the caller as an unrelated failure (it flaked in CI as
        # `concurrent.futures._base.CancelledError` in the websocket tests).
        await _settle(tasks)
        service.bus.unsubscribe(bus_queue)
        for symbol, _ in list(client.subscriptions):
            service.unsubscribe(symbol)
        with contextlib.suppress(Exception):
            await websocket.close()


async def _settle(tasks: list[asyncio.Task[Any]]) -> None:
    """Wait for cancelled handlers, ignoring the cancellation of the caller."""
    # When the caller itself is being cancelled the socket is already gone and
    # the handler results no longer matter.
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)


async def _handle_client_message(
    client: _Client, message: dict[str, Any], service: MarketDataService
) -> None:
    action = str(message.get("action", "")).lower()
    if action in {"ping", "heartbeat"}:
        client.send({"type": "pong", "ts": int(datetime.now(tz=UTC).timestamp() * 1000)})
        return
    if action == "pong":
        return
    if action == "unsubscribe":
        symbol = str(message.get("symbol", ""))
        timeframe = message.get("timeframe")
        if timeframe is None:
            for sym, _tf in list(client.subscriptions):
                if sym == symbol:
                    client.subscriptions.discard((sym, _tf))
        else:
            client.subscriptions.discard((symbol, str(timeframe)))
        client.send({"type": "feed_status", "status": "SUBSCRIBED", "detail": f"dropped {symbol}"})
        return
    if action != "subscribe":
        client.send(
            {"type": "error", "code": "bad_action", "message": f"unknown action {action!r}"}
        )
        return

    symbol = str(message.get("symbol", "")).upper()
    timeframe = str(message.get("timeframe", "1m"))
    try:
        tf = Timeframe(timeframe)
    except ValueError:
        client.send({"type": "error", "code": "bad_timeframe", "message": f"unsupported {timeframe}"})
        return

    if len(client.subscriptions) >= MAX_SUBSCRIPTIONS and (symbol, timeframe) not in client.subscriptions:
        client.send(
            {
                "type": "error",
                "code": "subscription_limit",
                "message": f"at most {MAX_SUBSCRIPTIONS} subscriptions per connection",
            }
        )
        return

    instrument = service.catalog.get(symbol)
    if instrument is None:
        client.send({"type": "error", "code": "unknown_instrument", "message": f"unknown {symbol}"})
        return

    try:
        series = await service.subscribe(symbol, timeframes=(tf,))
    except (CatalogError, Exception) as exc:
        log.warning("ws subscribe %s failed: %s", symbol, type(exc).__name__)
        client.send(
            {
                "type": "error",
                "code": "provider_unavailable",
                "message": "The market data provider is not available right now.",
                "symbol": symbol,
            }
        )
        return

    client.subscriptions.add((symbol, timeframe))
    client.send(
        {
            "type": "feed_status",
            "status": "SUBSCRIBED",
            "symbol": symbol,
            "timeframe": timeframe,
            "asset_class": instrument.asset_class.value,
            "entitlement": service.catalog.mapping_for(
                symbol, service.registry.select(symbol, timeframe=tf).provider_id  # type: ignore[union-attr]
            ).entitlement.value,
            "series": series,
        }
    )


# make the error responses consistent with the rest of the API envelope
@router.get("/asset-classes")
def asset_classes() -> dict[str, Any]:
    return {"ok": True, "data": {"asset_classes": [a.value for a in AssetClass]}}


def _json_error(request: Request, exc: HTTPException) -> JSONResponse:  # pragma: no cover
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "error": {"code": "request_failed", "message": exc.detail}},
    )
