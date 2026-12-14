"""Database engine, session factory and declarative base."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            echo=False,
            future=True,
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            # A strategy scan writes for many seconds while other requests keep
            # writing; 5 s made those writers fail with 'database is locked' and
            # the terminal showed a raw 500 instead of a read.
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

        return engine
    return create_engine(url, echo=False, future=True, pool_pre_ping=True)


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db() -> None:
    """Create tables. Import the model module first so metadata is populated."""
    from app import models  # noqa: F401  (import side-effect: register tables)
    from app.engines import learning_models  # noqa: F401  (engine signal/lesson tables)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


#: Columns added after the first release. `create_all` never alters an existing
#: table, so a small idempotent pass keeps old databases usable without Alembic.
_ADDED_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("users", "is_admin", "BOOLEAN NOT NULL DEFAULT 0"),
    # Added with the unified strategy layer: regime at publication time, so
    # performance can be broken down per market state. Nullable: historical rows
    # stay NULL rather than being given an invented regime.
    ("signals", "regime", "VARCHAR(24)"),
    # Added with plan enforcement on the terminal: the read a plan last paid for,
    # so refreshing the same bar does not burn a second signal.
    ("usage_daily", "last_signal_key", "VARCHAR(64)"),
    # Added with self-learning memory: a stable key per derived lesson.
    ("engine_lessons", "dedupe_key", "VARCHAR(120)"),
    # Provenance of a graded signal. Demo/seed history must never drive the desk's
    # gating: a synthetic record that benches a real lane is worse than no record.
    ("signals", "source", "VARCHAR(16)"),
    # Added with Telegram signal broadcast: delivery stamp, so a signal is sent once.
    ("signals", "notified_at", "INTEGER"),
    # Added with desk-wide broadcasting: one result message per signal, and the
    # evidence that justified the entry.
    ("signals", "result_notified_at", "INTEGER"),
    ("signals", "why_json", "TEXT"),
    # Added with MAE/MFE capture: how far a trade went for and against before it
    # settled. Nullable: historical rows stay unknown rather than being invented.
    ("signals", "mfe_r", "FLOAT"),
    ("signals", "mae_r", "FLOAT"),
    # Added with per-milestone results: which outcome was already announced.
    ("signals", "result_state", "VARCHAR(16)"),
)


def _add_missing_columns() -> None:
    from sqlalchemy import text

    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            existing = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}
            if column not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        # Seeded history has no card and no user: mark it so it can be excluded.
        conn.execute(
            text(
                "UPDATE signals SET source = 'seed' "
                "WHERE source IS NULL AND card_id IS NULL AND user_id IS NULL"
            )
        )
