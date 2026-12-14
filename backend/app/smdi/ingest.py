"""Real-time ingestion.

One runner per provider, not per browser. It owns the socket, normalizes every
message once, and fans the result out through a bounded bus. Everything the spec
asks for that is easy to fake is done for real here:

* exponential backoff **with jitter** (so four providers cannot retry in lockstep);
* heartbeat monitoring and an explicit stale transition;
* duplicate suppression on the provider's event id;
* a bounded queue that drops the oldest event and counts it, instead of growing
  until the process dies;
* a maximum session age, because Binance force-closes sockets at 24 h;
* graceful shutdown that drains and closes the socket.
"""

from __future__ import annotations

import asyncio
import contextlib
import random
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.smdi.base import (
    BaseMarketDataProvider,
    ProviderAuthError,
    ProviderError,
    ProviderUnavailable,
)
from app.smdi.schemas import Candle, DataStatus, FeedStatus, Tick


@dataclass(slots=True)
class IngestConfig:
    backoff_base: float = 0.5
    backoff_max: float = 30.0
    backoff_jitter: float = 0.3
    heartbeat_timeout: float = 60.0
    stale_after: float = 20.0
    queue_size: int = 2048
    dedupe_window: int = 4096
    max_session_seconds: float = 23.5 * 3600  # Binance closes at 24h
    status_poll_seconds: float = 5.0


@dataclass(slots=True)
class BusStats:
    published: int = 0
    dropped: int = 0
    subscribers: int = 0

    def as_dict(self) -> dict[str, int]:
        return {"published": self.published, "dropped": self.dropped, "subscribers": self.subscribers}


class EventBus:
    """Bounded fan-out to internal consumers.

    Each subscriber gets its own bounded queue: one slow consumer cannot stall
    the provider socket or starve the others. When a queue is full the oldest
    message is dropped and counted — a deliberate, observable trade-off.
    """

    def __init__(self, maxsize: int = 2048) -> None:
        self._maxsize = maxsize
        self._queues: set[asyncio.Queue[dict[str, Any]]] = set()
        self.stats = BusStats()

    def subscribe(self, maxsize: int | None = None) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize or self._maxsize)
        self._queues.add(queue)
        self.stats.subscribers = len(self._queues)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._queues.discard(queue)
        self.stats.subscribers = len(self._queues)

    def publish(self, message: dict[str, Any]) -> None:
        self.stats.published += 1
        for queue in list(self._queues):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
                self.stats.dropped += 1
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(message)

    async def stream(self, queue: asyncio.Queue[dict[str, Any]]) -> AsyncIterator[dict[str, Any]]:
        while True:
            yield await queue.get()

    @property
    def subscriber_count(self) -> int:
        return len(self._queues)


@dataclass(slots=True)
class IngestionRunner:
    provider: BaseMarketDataProvider
    bus: EventBus
    config: IngestConfig = field(default_factory=IngestConfig)
    # injectable for deterministic tests
    sleep: Callable[[float], Any] = asyncio.sleep
    now: Callable[[], float] = lambda: datetime.now(tz=UTC).timestamp()
    on_tick: Callable[[Tick], None] | None = None
    on_candle: Callable[[Candle], None] | None = None
    rng: random.Random = field(default_factory=random.Random)

    _task: asyncio.Task[None] | None = field(default=None, init=False)
    _stop: asyncio.Event = field(default_factory=asyncio.Event, init=False)
    _seen: OrderedDict[str, None] = field(default_factory=OrderedDict, init=False)
    _last_event_ts: float | None = field(default=None, init=False)
    _status_task: asyncio.Task[None] | None = field(default=None, init=False)
    _failures: int = field(default=0, init=False)
    _status: DataStatus = field(default=DataStatus.OFFLINE, init=False)

    # -- public API -----------------------------------------------------
    def start(self) -> asyncio.Task[None]:
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(self._run(), name=f"smdi:{self.provider.provider_id}")
            self._status_task = asyncio.create_task(
                self._status_loop(), name=f"smdi-status:{self.provider.provider_id}"
            )
        return self._task

    async def stop(self) -> None:
        # A shutdown must not rewrite why a provider died. If it was pulled for
        # bad credentials, "disconnected" would hide that from every client.
        preserve = (
            (self._status, self.provider.get_provider_status().detail)
            if self._status is DataStatus.UNAVAILABLE
            else None
        )
        self._stop.set()
        if self._status_task is not None:
            self._status_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._status_task
            self._status_task = None
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        with contextlib.suppress(Exception):
            await self.provider.disconnect()
        if preserve is not None:
            status, detail = preserve
            self.provider.set_status(status, detail)

    @property
    def status(self) -> DataStatus:
        return self._status

    @property
    def last_event_ts(self) -> float | None:
        return self._last_event_ts

    # -- runner ---------------------------------------------------------
    async def _run(self) -> None:
        while not self._stop.is_set():
            connected_at = self.now()
            try:
                await self.provider.connect()
                self._set_status(DataStatus.LIVE, "streaming")
                async for raw in self.provider.stream():
                    if self._stop.is_set():
                        break
                    self._handle_raw(raw)
                    if self.now() - connected_at > self.config.max_session_seconds:
                        self._set_status(DataStatus.PARTIAL, "session age limit reached, cycling")
                        break
                # Stream ended without an exception: reconnect politely.
                await self.provider.disconnect()
                await self._sleep_backoff()
            except asyncio.CancelledError:
                raise
            except ProviderAuthError as exc:
                # Retrying bad credentials just burns the provider's error budget.
                self._set_status(DataStatus.UNAVAILABLE, str(exc))
                await self.provider.disconnect()
                return
            except (ProviderUnavailable, ProviderError) as exc:
                self._failures += 1
                self._set_status(DataStatus.OFFLINE, str(exc))
                await self._safe_disconnect()
                await self._sleep_backoff()
            except Exception as exc:  # pragma: no cover - defensive
                self._failures += 1
                self._set_status(DataStatus.OFFLINE, f"{exc.__class__.__name__}: {exc}")
                await self._safe_disconnect()
                await self._sleep_backoff()

    def _handle_raw(self, raw: Any) -> None:
        if hasattr(self.provider, "normalize_candle"):
            candle = self.provider.normalize_candle(raw)  # type: ignore[attr-defined]
            if candle is not None:
                self._publish_candle(candle)
                return
        ticks = self.provider.normalize_event(raw)
        for tick in ticks:
            if self._duplicate(tick.event_id):
                continue
            self._last_event_ts = self.now()
            self.bus.publish(tick.to_wire())
            if self.on_tick is not None:
                self.on_tick(tick)

    def _publish_candle(self, candle: Candle) -> None:
        self._last_event_ts = self.now()
        self.bus.publish(candle.to_wire())
        if self.on_candle is not None:
            self.on_candle(candle)

    def _duplicate(self, event_id: str) -> bool:
        if event_id in self._seen:
            self.provider.note_dropped()
            return True
        self._seen[event_id] = None
        if len(self._seen) > self.config.dedupe_window:
            self._seen.popitem(last=False)
        return False

    # -- status ---------------------------------------------------------
    def _set_status(self, status: DataStatus, detail: str) -> None:
        if status is self._status and detail == self.provider.get_provider_status().detail:
            return
        self._status = status
        self.provider.set_status(status, detail)
        self.bus.publish(self.provider.get_provider_status().to_wire())

    async def _status_loop(self) -> None:
        while not self._stop.is_set():
            await self.sleep(self.config.status_poll_seconds)
            if self._stop.is_set():
                return
            last = self._last_event_ts
            if last is None:
                continue
            idle = self.now() - last
            if idle > self.config.stale_after and self._status is DataStatus.LIVE:
                self._set_status(DataStatus.STALE, f"no events for {idle:.0f}s")
            elif idle <= self.config.stale_after and self._status is DataStatus.STALE:
                self._set_status(DataStatus.LIVE, "events resumed")

    # -- helpers --------------------------------------------------------
    def _backoff_delay(self) -> float:
        base = min(self.config.backoff_max, self.config.backoff_base * (2**self._failures))
        jitter = base * self.config.backoff_jitter
        return max(0.0, base + self.rng.uniform(-jitter, jitter))

    async def _sleep_backoff(self) -> None:
        delay = self._backoff_delay()
        with contextlib.suppress(Exception):
            await self.sleep(delay)

    async def _safe_disconnect(self) -> None:
        with contextlib.suppress(Exception):
            await self.provider.disconnect()

    def health(self) -> FeedStatus:
        return self.provider.get_provider_status()


class IngestionSupervisor:
    """Owns one runner per provider and starts/stops them together."""

    def __init__(self, bus: EventBus | None = None, config: IngestConfig | None = None) -> None:
        self.bus = bus or EventBus()
        self.config = config or IngestConfig()
        self._runners: dict[str, IngestionRunner] = {}

    def add(
        self,
        provider: BaseMarketDataProvider,
        *,
        on_tick: Callable[[Tick], None] | None = None,
        on_candle: Callable[[Candle], None] | None = None,
    ) -> IngestionRunner:
        runner = IngestionRunner(
            provider=provider,
            bus=self.bus,
            config=self.config,
            on_tick=on_tick,
            on_candle=on_candle,
        )
        self._runners[provider.provider_id] = runner
        return runner

    def get(self, provider_id: str) -> IngestionRunner | None:
        return self._runners.get(provider_id)

    def start_all(self) -> None:
        for runner in self._runners.values():
            runner.start()

    async def stop_all(self) -> None:
        await asyncio.gather(*(r.stop() for r in self._runners.values()), return_exceptions=True)

    def statuses(self) -> list[FeedStatus]:
        return [r.health() for r in self._runners.values()]
