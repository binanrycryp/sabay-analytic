"""Persistence for candles and provider state.

Two tables, both indexed for the only queries the desk actually runs:

    md_candles        one row per (provider, symbol, timeframe, open_time)
    md_provider_state one row per provider — last known status

Ticks are **not** persisted: a public feed can emit tens of thousands per minute
and there is no retention policy that makes that worthwhile on an 8 GB box. The
forming candle lives in memory; only closed bars are written.

The models hang off the application's existing ``Base`` so the same engine,
session factory and test harness work unchanged.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, Index, Integer, Numeric, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.db import Base
from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    Timeframe,
    VolumeType,
    epoch_ms,
    from_epoch_ms,
)

PRICE_NUMERIC = Numeric(24, 10)


class MdCandleRow(Base):
    __tablename__ = "md_candles"

    provider: Mapped[str] = mapped_column(String(24), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(8), primary_key=True)
    open_time_ms: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    close_time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    asset_class: Mapped[str] = mapped_column(String(12), nullable=False)
    open: Mapped[Decimal] = mapped_column(PRICE_NUMERIC, nullable=False)
    high: Mapped[Decimal] = mapped_column(PRICE_NUMERIC, nullable=False)
    low: Mapped[Decimal] = mapped_column(PRICE_NUMERIC, nullable=False)
    close: Mapped[Decimal] = mapped_column(PRICE_NUMERIC, nullable=False)
    volume: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    volume_type: Mapped[str] = mapped_column(String(12), nullable=False, default="NONE")
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    data_status: Mapped[str] = mapped_column(String(12), nullable=False)
    source_metadata: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (
        Index("ix_md_candles_lookup", "symbol", "timeframe", "open_time_ms"),
        Index("ix_md_candles_provider", "provider", "symbol", "open_time_ms"),
    )

    def to_candle(self) -> Candle:
        return Candle(
            provider=self.provider,
            symbol=self.symbol,
            asset_class=AssetClass(self.asset_class),
            timeframe=Timeframe(self.timeframe),
            open_time=from_epoch_ms(self.open_time_ms),
            close_time=from_epoch_ms(self.close_time_ms),
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
            volume=self.volume,
            volume_type=VolumeType(self.volume_type),
            is_closed=self.is_closed,
            data_status=DataStatus(self.data_status),
            source_metadata=_load_json(self.source_metadata),
        )


class MdProviderStateRow(Base):
    __tablename__ = "md_provider_state"

    provider: Mapped[str] = mapped_column(String(24), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_event_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reconnects: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dropped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)


# ── writes ───────────────────────────────────────────────────────────────────


def save_candles(session: Session, candles: list[Candle]) -> int:
    """Insert closed candles, updating rows that already exist.

    Only ``is_closed`` candles are stored: a forming bar is a moving target and
    writing it would turn every chart reload into a history rewrite.
    """
    written = 0
    for candle in candles:
        if not candle.is_closed:
            continue
        key = {
            "provider": candle.provider,
            "symbol": candle.symbol,
            "timeframe": candle.timeframe.value,
            "open_time_ms": epoch_ms(candle.open_time),
        }
        row = session.get(MdCandleRow, tuple(key.values()))
        values = {
            "close_time_ms": epoch_ms(candle.close_time),
            "asset_class": candle.asset_class.value,
            "open": candle.open,
            "high": candle.high,
            "low": candle.low,
            "close": candle.close,
            "volume": candle.volume,
            "volume_type": candle.volume_type.value,
            "is_closed": candle.is_closed,
            "data_status": candle.data_status.value,
            "source_metadata": _dump_json(candle.source_metadata),
            "updated_at_ms": epoch_ms(candle.close_time),
        }
        if row is None:
            session.add(MdCandleRow(**key, **values))
        else:
            for name, value in values.items():
                setattr(row, name, value)
        written += 1
    return written


def save_provider_state(session: Session, payload: dict[str, Any]) -> None:
    provider = str(payload["provider"])
    row = session.get(MdProviderStateRow, provider)
    values = {
        "status": str(payload.get("status", "OFFLINE")),
        "detail": str(payload.get("detail", ""))[:500],
        "connected": bool(payload.get("connected", False)),
        "last_event_ms": int(payload["last_event_ts"]) if payload.get("last_event_ts") else None,
        "reconnects": int(payload.get("reconnects", 0)),
        "dropped": int(payload.get("dropped_events", 0)),
        "updated_at_ms": int(payload.get("updated_ts", 0)),
    }
    if row is None:
        session.add(MdProviderStateRow(provider=provider, **values))
    else:
        for name, value in values.items():
            setattr(row, name, value)


# ── reads ────────────────────────────────────────────────────────────────────


def load_candles(
    session: Session,
    *,
    symbol: str,
    timeframe: Timeframe | str,
    provider: str | None = None,
    limit: int = 500,
) -> list[Candle]:
    tf = timeframe.value if isinstance(timeframe, Timeframe) else str(timeframe)
    statement = select(MdCandleRow).where(
        MdCandleRow.symbol == symbol, MdCandleRow.timeframe == tf
    )
    if provider is not None:
        statement = statement.where(MdCandleRow.provider == provider)
    statement = statement.order_by(MdCandleRow.open_time_ms.desc()).limit(max(1, limit))
    rows = list(session.scalars(statement))
    return [row.to_candle() for row in reversed(rows)]


def prune_candles(session: Session, *, before: datetime, timeframe: Timeframe) -> int:
    """Retention: drop bars older than ``before`` for one timeframe."""
    cutoff = epoch_ms(before)
    rows = list(
        session.scalars(
            select(MdCandleRow).where(
                MdCandleRow.timeframe == timeframe.value, MdCandleRow.open_time_ms < cutoff
            )
        )
    )
    for row in rows:
        session.delete(row)
    return len(rows)


# ── helpers ──────────────────────────────────────────────────────────────────


def _dump_json(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value, default=str, separators=(",", ":"))


def _load_json(value: str) -> dict[str, Any]:
    import json

    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


__all__ = [
    "MdCandleRow",
    "MdProviderStateRow",
    "load_candles",
    "prune_candles",
    "save_candles",
    "save_provider_state",
]
