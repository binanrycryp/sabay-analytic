"""Ingestion: reconnect, backoff, dedupe, freshness and bounded fan-out.

Every test drives the runner with an injected sleep so reconnects happen
instantly and deterministically; no real socket, no wall clock dependency.
"""

from __future__ import annotations

import asyncio

from app.smdi.catalog import DEFAULT_CATALOG
from app.smdi.ingest import EventBus, IngestConfig, IngestionRunner
from app.smdi.schemas import DataStatus
from tests.smdi.conftest import FakeProvider, make_tick


def run(coro):
    # a fresh loop per call: another test may have closed the default one
    return asyncio.run(coro)


async def drive(provider: FakeProvider, *, config: IngestConfig | None = None, cycles: int = 3) -> tuple[IngestionRunner, EventBus]:
    bus = EventBus(maxsize=16)
    runner = IngestionRunner(
        provider=provider,
        bus=bus,
        config=config or IngestConfig(status_poll_seconds=0.01, stale_after=0.01),
        sleep=_instant,
        now=_fake_clock(),
    )
    task = runner.start()
    for _ in range(cycles):
        await asyncio.sleep(0)
    await runner.stop()
    for t in (task,):
        if not t.done():
            t.cancel()
    return runner, bus


async def _instant(_seconds: float) -> None:
    await asyncio.sleep(0)


def _fake_clock(start: float = 1_000.0):
    state = {"now": start}

    def now() -> float:
        state["now"] += 0.001
        return state["now"]

    return now


def test_event_bus_drops_oldest_when_a_consumer_stalls():
    bus = EventBus(maxsize=2)
    queue = bus.subscribe()
    for i in range(5):
        bus.publish({"i": i})
    assert bus.stats.dropped == 3
    assert queue.qsize() == 2
    assert queue.get_nowait() == {"i": 3}


def test_event_bus_isolates_slow_and_fast_subscribers():
    bus = EventBus(maxsize=2)
    slow = bus.subscribe()
    fast = bus.subscribe()
    for i in range(4):
        bus.publish({"i": i})
        fast.get_nowait()
    assert slow.qsize() == 2
    assert bus.stats.dropped >= 2


def test_duplicate_events_are_suppressed_before_the_bus():
    tick = make_tick(event_id="dup-1")
    provider = FakeProvider(DEFAULT_CATALOG, payloads=[tick, tick, tick])

    async def scenario() -> tuple[int, IngestionRunner]:
        bus = EventBus(maxsize=16)
        runner = IngestionRunner(provider=provider, bus=bus, sleep=_instant)
        queue = bus.subscribe()
        runner._handle_raw(tick)
        runner._handle_raw(tick)
        return queue.qsize(), runner

    size, _runner = asyncio.run(scenario())
    assert size == 1
    assert provider.get_provider_status().dropped_events == 1


def test_backoff_grows_and_is_jittered_but_bounded():
    provider = FakeProvider(DEFAULT_CATALOG)
    runner = IngestionRunner(provider=provider, bus=EventBus(), sleep=_instant)
    runner._failures = 0
    first = runner._backoff_delay()
    runner._failures = 3
    third = runner._backoff_delay()
    runner._failures = 20
    capped = runner._backoff_delay()
    assert 0 < first < third
    assert capped <= runner.config.backoff_max * (1 + runner.config.backoff_jitter) + 1e-9


def test_auth_failure_stops_retrying_instead_of_burning_the_account():
    provider = FakeProvider(DEFAULT_CATALOG, raise_auth=True)

    async def scenario():
        runner = IngestionRunner(provider=provider, bus=EventBus(), sleep=_instant)
        task = runner.start()
        await asyncio.sleep(0.05)
        done = task.done()
        await runner.stop()
        return done, provider

    done, provider = asyncio.run(scenario())
    assert done is True
    assert provider.connect_calls == 1
    assert provider.get_provider_status().status is DataStatus.UNAVAILABLE


def test_transient_failures_reconnect():
    provider = FakeProvider(DEFAULT_CATALOG, fail_times=2, payloads=[make_tick()])

    async def scenario():
        runner = IngestionRunner(provider=provider, bus=EventBus(), sleep=_instant)
        runner.start()
        for _ in range(60):
            await asyncio.sleep(0.001)
            if provider.connect_calls >= 3:
                break
        await runner.stop()
        return provider

    provider = asyncio.run(scenario())
    assert provider.connect_calls >= 3


def test_stale_transition_is_announced_on_the_bus():
    bus = EventBus(maxsize=64)
    provider = FakeProvider(DEFAULT_CATALOG)
    clock = {"t": 100.0}
    runner = IngestionRunner(
        provider=provider,
        bus=bus,
        config=IngestConfig(stale_after=5.0, status_poll_seconds=0.0),
        sleep=_instant,
        now=lambda: clock["t"],
    )
    queue = bus.subscribe()
    provider.set_status(DataStatus.LIVE, "streaming")
    provider.mark_event()
    runner._status = DataStatus.LIVE
    runner._last_event_ts = 100.0

    async def scenario():
        task = asyncio.create_task(runner._status_loop())
        clock["t"] = 200.0
        for _ in range(20):
            await asyncio.sleep(0)
            if not queue.empty():
                break
        runner._stop.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
    messages = []
    while not queue.empty():
        messages.append(queue.get_nowait())
    stale = [m for m in messages if m.get("status") == "STALE"]
    assert stale, messages
    assert "no events" in stale[0]["detail"]


def test_shutdown_closes_the_provider():
    provider = FakeProvider(DEFAULT_CATALOG)

    async def scenario():
        runner = IngestionRunner(provider=provider, bus=EventBus(), sleep=_instant)
        runner.start()
        await asyncio.sleep(0)
        await runner.stop()
        return provider

    provider = asyncio.run(scenario())
    assert provider.get_provider_status().status is DataStatus.OFFLINE
    assert provider.disconnect_calls >= 1
