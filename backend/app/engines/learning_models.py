"""Persistence tables for signal lifecycle and validated lessons.

Timestamps follow the existing schema convention: epoch milliseconds (UTC).
"""

from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class EngineSignal(Base):
    __tablename__ = "engine_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    asset_class: Mapped[str] = mapped_column(String(16), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    entry: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float] = mapped_column(Float, nullable=False)
    tp1: Mapped[float] = mapped_column(Float, nullable=False)
    tp2: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    published_at: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    outcome_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    r_multiple: Mapped[float | None] = mapped_column(Float, nullable=True)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class EngineReview(Base):
    __tablename__ = "engine_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("engine_signals.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")


class EngineLesson(Base):
    __tablename__ = "engine_lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    tags: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    source_signal_id: Mapped[int | None] = mapped_column(
        ForeignKey("engine_signals.id", ondelete="SET NULL"), nullable=True
    )
    #: Stable identity for a derived lesson (``overall``, ``pair:XAUUSD:15m``), so
    #: re-deriving after a new outcome updates the numbers instead of appending a
    #: near-duplicate row on every sweep.
    dedupe_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    created_at: Mapped[int] = mapped_column(Integer, nullable=False, index=True)


Index("ix_engine_lessons_category_created", EngineLesson.category, EngineLesson.created_at)
