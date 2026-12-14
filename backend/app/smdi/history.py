"""Historical series retrieval.

Responsibilities kept here, away from the providers and the API:

* choose exactly one provider and refuse rather than substitute;
* respect the provider's declared bar cap instead of asking for a number the
  plan cannot serve;
* cache per (provider, symbol, timeframe, window) with a short TTL so a chart
  reload does not spend a credit;
* de-duplicate and order by open time, report gaps, and carry provenance all the
  way to the response.
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.smdi.base import ProviderRateLimited, ProviderUnavailable
from app.smdi.catalog import MappingUnavailable, UnknownInstrument
from app.smdi.quality import detect_gaps
from app.smdi.registry import ProviderRegistry
from app.smdi.schemas import Candle, DataStatus, Timeframe

log = logging.getLogger("smdi.history")


@dataclass(slots=True)
class HistoryResult:
    symbol: str
    provider: str
    timeframe: Timeframe
    candles: list[Candle]
    status: DataStatus
    entitlement: DataStatus
    cached: bool
    gaps: list[tuple[datetime, datetime]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # State of the *live stream*, which is deliberately not the same thing as the
    # quality of these bars: a REST history call can return perfect bars while
    # the socket is down, and a UI must be able to say both.
    stream_status: DataStatus = DataStatus.OFFLINE

    def to_wire(self, *, chart: bool = True) -> dict[str, Any]:
        rows = [c.to_chart() for c in self.candles] if chart else [c.to_wire() for c in self.candles]
        return {
            "symbol": self.symbol,
            "provider": self.provider,
            "timeframe": self.timeframe.value,
            "status": self.status.value,
            "entitlement": self.entitlement.value,
            "stream": self.stream_status.value,
            "cached": self.cached,
            "count": len(self.candles),
            "gaps": [
                {
                    "after_ts": int(a.timestamp() * 1000),
                    "before_ts": int(b.timestamp() * 1000),
                }
                for a, b in self.gaps
            ],
            "notes": self.notes,
            "candles": rows,
            "provenance": {
                "provider": self.provider,
                "source": self.provider,
                "status": self.status.value,
            },
        }


@dataclass(slots=True)
class _CacheEntry:
    result: HistoryResult
    expires_at: float


class HistoryService:
    def __init__(
        self,
        registry: ProviderRegistry,
        *,
        cache_ttl: float = 20.0,
        cache_entries: int = 256,
        clock: Any = time.monotonic,
    ) -> None:
        self.registry = registry
        self.cache_ttl = cache_ttl
        self._cache: OrderedDict[tuple[Any, ...], _CacheEntry] = OrderedDict()
        self._max = max(8, cache_entries)
        self._clock = clock

    # -- public ---------------------------------------------------------
    async def candles(
        self,
        symbol: str,
        timeframe: Timeframe | str,
        *,
        limit: int = 500,
        provider_id: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        use_cache: bool = True,
    ) -> HistoryResult:
        tf = timeframe if isinstance(timeframe, Timeframe) else Timeframe(timeframe)
        provider = self.registry.select(symbol, provider_id=provider_id, timeframe=tf)
        capability = provider.capabilities
        notes: list[str] = [capability.historical_limit_note]
        requested = max(1, min(limit, capability.historical_max_bars))

        key = (provider.provider_id, symbol, tf.value, requested, start, end)
        if use_cache:
            hit = self._cache.get(key)
            if hit is not None and hit.expires_at > self._clock():
                result = hit.result
                return HistoryResult(
                    symbol=result.symbol,
                    provider=result.provider,
                    timeframe=result.timeframe,
                    candles=result.candles,
                    status=result.status,
                    entitlement=result.entitlement,
                    cached=True,
                    gaps=result.gaps,
                    notes=result.notes,
                    stream_status=result.stream_status,
                )

        try:
            candles = await provider.get_historical_candles(
                symbol, tf, start=start, end=end, limit=requested
            )
        except (ProviderRateLimited, ProviderUnavailable) as exc:
            # Stale-while-revalidate, bounded: a provider that is throttled or
            # briefly down must not blank a chart that already has good bars.
            # The bars keep their own timestamps, so `_status_for` below still
            # downgrades them to STALE once they are old enough.
            cached = self._cache.get(key)
            if cached is None:
                if isinstance(exc, ProviderRateLimited):
                    raise ProviderRateLimited(
                        f"{provider.provider_id}: {exc}".strip(),
                        retry_after_seconds=exc.retry_after_seconds,
                    ) from exc
                raise
            log.warning(
                "smdi: serving cached %s %s bars after %s: %s",
                symbol,
                tf.value,
                type(exc).__name__,
                exc,
            )
            prior = cached.result
            return HistoryResult(
                symbol=prior.symbol,
                provider=prior.provider,
                timeframe=prior.timeframe,
                candles=prior.candles,
                # Even if the cached bars are still fresh, this read did not
                # succeed: cap the quality at PARTIAL so the UI cannot present a
                # failed fetch as a clean live read.
                status=_cap_status(
                    _status_for(prior.entitlement, bool(prior.gaps), prior.candles, tf),
                    DataStatus.PARTIAL,
                ),
                entitlement=prior.entitlement,
                cached=True,
                gaps=prior.gaps,
                notes=[
                    *prior.notes,
                    f"Served from cache: {provider.provider_id} answered {type(exc).__name__}.",
                ],
                stream_status=provider.get_provider_status().status,
            )

        candles = _normalize(candles, provider.provider_id, symbol, tf)
        entitlement = provider._entitlement_for(symbol)
        gaps = detect_gaps(candles, tf)
        stream_status = provider.get_provider_status().status
        status = _status_for(entitlement, bool(gaps), candles, tf)
        if gaps:
            notes.append(
                f"{len(gaps)} gap(s) in the returned window. Gaps are reported, never filled."
            )

        result = HistoryResult(
            symbol=symbol,
            provider=provider.provider_id,
            timeframe=tf,
            candles=candles,
            status=status,
            entitlement=entitlement,
            cached=False,
            gaps=gaps,
            notes=notes,
            stream_status=stream_status,
        )
        if use_cache and candles:
            self._store(key, result)
        return result

    # -- cache ----------------------------------------------------------
    def _store(self, key: tuple[Any, ...], result: HistoryResult) -> None:
        self._cache[key] = _CacheEntry(result=result, expires_at=self._clock() + self.cache_ttl)
        while len(self._cache) > self._max:
            self._cache.popitem(last=False)

    def invalidate(self, symbol: str | None = None) -> int:
        if symbol is None:
            removed = len(self._cache)
            self._cache.clear()
            return removed
        keys = [k for k in self._cache if k[1] == symbol]
        for key in keys:
            self._cache.pop(key, None)
        return len(keys)


def _normalize(
    candles: list[Candle], provider_id: str, symbol: str, timeframe: Timeframe
) -> list[Candle]:
    """Keep the provider's own records, but drop duplicates and order them."""
    by_open: dict[datetime, Candle] = {}
    for candle in candles:
        if candle.provider != provider_id or candle.symbol != symbol:
            raise ProviderUnavailable(
                f"{provider_id} returned a candle for {candle.symbol}/{candle.provider} "
                f"while {symbol} was requested"
            )
        if candle.timeframe is not timeframe:
            raise ProviderUnavailable(
                f"{provider_id} returned {candle.timeframe.value} bars for a "
                f"{timeframe.value} request"
            )
        # The first record wins: a later duplicate is the same bar re-sent.
        by_open.setdefault(candle.open_time, candle)
    return [by_open[key] for key in sorted(by_open)]


#: Worse is smaller. Used to cap a status, never to inflate one.
_SEVERITY = [
    DataStatus.UNAVAILABLE,
    DataStatus.OFFLINE,
    DataStatus.STALE,
    DataStatus.PARTIAL,
    DataStatus.DELAYED,
    DataStatus.LIVE,
]


def _cap_status(status: DataStatus, ceiling: DataStatus) -> DataStatus:
    return status if _SEVERITY.index(status) <= _SEVERITY.index(ceiling) else ceiling


def _status_for(
    entitlement: DataStatus,
    has_gaps: bool,
    candles: list[Candle],
    timeframe: Timeframe,
) -> DataStatus:
    """Quality of the *returned bars*, not of the socket.

    A history read that came back with usable bars is at worst `STALE` (the newest
    bar is old) or `PARTIAL` (there is a hole, or the plan is a subset of the
    market). Claiming `OFFLINE` while showing fresh, real bars would train users to
    ignore the status, which defeats the point of having one.
    """
    if entitlement is DataStatus.UNAVAILABLE or not candles:
        return DataStatus.UNAVAILABLE
    if entitlement is DataStatus.DELAYED:
        return DataStatus.DELAYED

    newest = candles[-1].open_time
    now = datetime.now(tz=UTC)
    bar_seconds = timeframe.seconds
    age = (now - newest).total_seconds()
    # Two full bars of slack: the newest bar is only closed once its window ends.
    if age > bar_seconds * 3:
        return DataStatus.STALE
    if has_gaps or entitlement is DataStatus.PARTIAL:
        return DataStatus.PARTIAL
    return DataStatus.LIVE


__all__ = ["HistoryResult", "HistoryService", "MappingUnavailable", "UnknownInstrument"]
