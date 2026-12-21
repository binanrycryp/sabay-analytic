"""What the desk has measured about itself, written for a model to read.

This is the honest half of "self-learning": no weights are trained and no rule
changes silently. Instead every closed, non-seeded read is counted, a few
statements are derived from those counts with their sample size attached, and the
result is handed to the model as **evidence about its own past** — labelled as
such, so a 3-sample pattern can never read like a law.

Two rules hold everything together:

* **Nothing is invented.** A statement only exists when the rows behind it exist,
  and it always carries `n=`. With no closed reads the block is simply empty.
* **Demo rows never teach.** Signals with ``source = "seed"`` are excluded, so a
  seeded history cannot flatter the record the model is told about.

Derived lessons are upserted on a stable key (``overall``, ``symbol:XAUUSD``,
``mistake:BUY:BEARISH``), so re-deriving after a new outcome updates the numbers
instead of piling up near-duplicate rows.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DBSession

from app.core.timeutil import now_ms
from app.engines.learning_models import EngineLesson
from app.models import AgentRead, Signal

#: A read is finished when the market took it somewhere and the grader said where.
CLOSED_STATES = ("tp1", "tp2", "sl", "tp1_sl", "timed_out")
#: Below this, a lesson is shown but not marked validated.
LESSON_MAX_AGE_MS = 120 * 24 * 3600 * 1000
MIN_VALIDATED = 8


def _closed_signals(db: DBSession, *, symbol: str | None = None, timeframe: str | None = None) -> list[Signal]:
    # NULL source is a real desk/card signal (cards never set ``source``); only the
    # seeded demo rows are excluded. ``!= "seed"`` alone drops NULL in SQL, which is
    # how every Terminal/card signal used to be hidden from the desk's own memory.
    stmt = select(Signal).where(
        Signal.state.in_(CLOSED_STATES),
        or_(Signal.source.is_(None), Signal.source != "seed"),
        Signal.r_multiple.is_not(None),
    )
    if symbol:
        stmt = stmt.where(Signal.symbol == symbol.upper())
    if timeframe:
        stmt = stmt.where(Signal.timeframe == timeframe)
    return list(db.scalars(stmt.order_by(Signal.closed_at.desc())).all())


def stats(rows: list[Signal]) -> dict[str, Any]:
    """Counts a reader can check: how many, how many reached the first target, mean R."""
    total = len(rows)
    if not total:
        return {
            "closed": 0,
            "hits": 0,
            "hit_rate": None,
            "wins": 0,
            "win_rate": None,
            "expectancy_r": None,
        }
    # Win/loss is defined on realised R: a win is r_multiple > 0. "Reached TP1 or
    # better" is reported separately because tp1_sl closed positive after a partial,
    # not as a TP1 hit, and timed_out at market is not a target hit at all.
    hits = sum(1 for row in rows if row.state in ("tp1", "tp2", "tp1_sl"))
    wins = sum(1 for row in rows if float(row.r_multiple or 0.0) > 0)
    rs = [float(row.r_multiple or 0.0) for row in rows]
    return {
        "closed": total,
        "hits": hits,
        "hit_rate": round(hits / total, 4),
        "wins": wins,
        "win_rate": round(wins / total, 4),
        "expectancy_r": round(sum(rs) / total, 3),
        "last_outcomes": [row.state for row in rows[:5]],
    }


def _fmt(scope: str, data: dict[str, Any]) -> str:
    return (
        f"{scope}: {data['wins']} of {data['closed']} closed reads were winners "
        f"({round((data['win_rate'] or 0) * 100)}% win rate, r>0), "
        f"{data['hits']} reached TP1 or better, mean {data['expectancy_r']:+.2f}R"
    )


def _upsert(db: DBSession, *, key: str, category: str, statement: str, sample: int, tags: str) -> None:
    row = db.scalar(select(EngineLesson).where(EngineLesson.dedupe_key == key))
    validated = sample >= MIN_VALIDATED
    if row is None:
        db.add(
            EngineLesson(
                category=category,
                statement=statement,
                validated=validated,
                sample_size=sample,
                tags=tags,
                created_at=now_ms(),
                dedupe_key=key,
            )
        )
        return
    row.statement = statement
    row.sample_size = sample
    row.validated = validated
    row.tags = tags
    row.category = category
    # Refresh the timestamp so stale lessons age out; numbers stay current.
    row.created_at = now_ms()


def derive(db: DBSession) -> list[dict[str, Any]]:
    """Recompute the lessons from the graded record. Idempotent by design."""
    rows = _closed_signals(db)
    if not rows:
        return []
    fresh_keys: set[str] = set()

    _upsert(
        db,
        key="overall",
        category="trade_memory",
        statement=_fmt("the desk overall", stats(rows)),
        sample=len(rows),
        tags="scope:overall",
    )

    by_symbol: dict[str, list[Signal]] = {}
    by_pair: dict[tuple[str, str], list[Signal]] = {}
    by_mistake: dict[tuple[str, str], list[Signal]] = {}
    fresh_keys.update({"overall"})
    for row in rows:
        by_symbol.setdefault(row.symbol, []).append(row)
        by_pair.setdefault((row.symbol, row.timeframe), []).append(row)
        regime = (row.regime or "").upper()
        if regime in ("TRENDING_UP", "TRENDING_DOWN", "RANGE", "BEARISH", "BULLISH"):
            # Only where the trade fought the regime: that is the mistake worth
            # remembering, and it is the one a model keeps repeating.
            # BUY into a falling regime, or SELL into a rising one. Both halves
            # must be parenthesised: without them `or "BEAR" in regime` applies
            # to every row, so a SELL in a bearish regime was recorded as a
            # mistake it is not.
            against = (row.direction == "BUY" and ("DOWN" in regime or "BEAR" in regime)) or (
                row.direction == "SELL" and ("UP" in regime or "BULL" in regime)
            )
            if against:
                by_mistake.setdefault((row.direction, regime), []).append(row)

    for symbol, bucket in by_symbol.items():
        if len(bucket) < 3:
            continue
        fresh_keys.add(f"symbol:{symbol}")
        _upsert(
            db,
            key=f"symbol:{symbol}",
            category="market_memory",
            statement=_fmt(symbol, stats(bucket)),
            sample=len(bucket),
            tags=f"scope:symbol,symbol:{symbol.lower()}",
        )

    for (symbol, timeframe), bucket in by_pair.items():
        if len(bucket) < 3:
            continue
        fresh_keys.add(f"pair:{symbol}:{timeframe}")
        _upsert(
            db,
            key=f"pair:{symbol}:{timeframe}",
            category="market_memory",
            statement=_fmt(f"{symbol} {timeframe}", stats(bucket)),
            sample=len(bucket),
            tags=f"scope:pair,symbol:{symbol.lower()},tf:{timeframe}",
        )

    for (side, regime), bucket in by_mistake.items():
        if len(bucket) < 3:
            continue
        data = stats(bucket)
        fresh_keys.add(f"mistake:{side}:{regime}")
        _upsert(
            db,
            key=f"mistake:{side}:{regime}",
            category="mistake_memory",
            statement=(
                f"{side} reads taken while the regime was {regime}: "
                f"{data['wins']} of {data['closed']} were winners "
                f"({round((data['win_rate'] or 0) * 100)}% win rate), "
                f"{data['hits']} reached TP1 or better, mean {data['expectancy_r']:+.2f}R"
            ),
            sample=len(bucket),
            tags=f"scope:mistake,side:{side.lower()},regime:{regime.lower()}",
        )

    # Stale derived lessons (keys no longer produced by the current record) are
    # removed so old thresholds cannot keep advising the model after the data changed.
    stale = db.scalars(
        select(EngineLesson).where(EngineLesson.dedupe_key.is_not(None))
    ).all()
    for row in stale:
        if row.dedupe_key not in fresh_keys:
            db.delete(row)
    db.flush()
    return lessons(db)


def lessons(db: DBSession, *, symbol: str | None = None, timeframe: str | None = None) -> list[dict[str, Any]]:
    """The stored lessons, most useful first: this pair, this symbol, then the desk."""
    cutoff = now_ms() - LESSON_MAX_AGE_MS
    rows = list(
        db.scalars(
            select(EngineLesson)
            .where(EngineLesson.created_at >= cutoff)
            .order_by(EngineLesson.created_at.desc())
        ).all()
    )
    pair_key = f"pair:{symbol.upper()}:{timeframe}" if symbol and timeframe else None
    symbol_key = f"symbol:{symbol.upper()}" if symbol else None

    def rank(row: EngineLesson) -> tuple[int, int]:
        if row.dedupe_key == pair_key:
            return (0, -row.sample_size)
        if row.dedupe_key == symbol_key:
            return (1, -row.sample_size)
        if (row.dedupe_key or "").startswith("mistake:"):
            return (2, -row.sample_size)
        return (3, -row.sample_size)

    out = []
    for row in sorted(rows, key=rank):
        out.append(
            {
                "id": row.id,
                "key": row.dedupe_key,
                "category": row.category,
                "statement": row.statement,
                "sample_size": row.sample_size,
                "validated": row.validated,
                "tags": [tag for tag in (row.tags or "").split(",") if tag],
            }
        )
    return out


def prompt_block(db: DBSession, symbol: str, timeframe: str, *, limit: int = 4) -> str | None:
    """The text handed to the model. ``None`` when the desk has nothing measured."""
    picked = [row for row in lessons(db, symbol=symbol, timeframe=timeframe) if row["sample_size"] >= 3][:limit]
    if not picked:
        return None
    pair_rows = _closed_signals(db, symbol=symbol, timeframe=timeframe)[:5]
    lines = [
        "DESK MEMORY — measured from this desk's own closed reads. It is evidence,",
        "not a rule: weigh it, never cite it as a number you were not given, and say",
        "so if it contradicts the evidence in front of you.",
    ]
    lines += [f"- {row['statement']} [n={row['sample_size']}]" for row in picked]
    if pair_rows:
        states = ", ".join(row.state.upper() for row in pair_rows)
        lines.append(f"- last {len(pair_rows)} closed on this pair: {states}")
    # What the desk has been declining to trade is memory too: a model that keeps
    # producing setups where the desk has learned to wait is repeating a mistake.
    reads = list(
        db.scalars(
            select(AgentRead)
            .where(AgentRead.symbol == symbol.upper(), AgentRead.timeframe == timeframe)
            .order_by(AgentRead.created_at.desc())
            .limit(40)
        ).all()
    )
    if reads:
        no_setup = sum(1 for row in reads if row.decision in ("NO_SETUP", "NO_TRADE"))
        lines.append(
            f"- of the last {len(reads)} reads on this pair the desk declined {no_setup} "
            f"({round(100 * no_setup / len(reads))}%)"
        )
    return "\n".join(lines)


def demo_stats(db: DBSession, *, symbol: str | None = None, timeframe: str | None = None) -> dict[str, Any]:
    """The seeded history, counted separately and never used to teach.

    A demo account carries invented outcomes. They are shown with their own label so
    a reader can see the desk has history at all, but they never enter a lesson or a
    prompt — otherwise the model would be taught the seed file.
    """
    stmt = select(Signal).where(
        Signal.state.in_(CLOSED_STATES),
        Signal.source == "seed",
        Signal.r_multiple.is_not(None),
    )
    if symbol:
        stmt = stmt.where(Signal.symbol == symbol.upper())
    if timeframe:
        stmt = stmt.where(Signal.timeframe == timeframe)
    return stats(list(db.scalars(stmt).all()))


def snapshot(db: DBSession, symbol: str | None = None, timeframe: str | None = None) -> dict[str, Any]:
    """Everything the page needs to show what the model is being told."""
    rows = _closed_signals(db, symbol=symbol, timeframe=timeframe)
    return {
        "stats": stats(rows),
        "demo": demo_stats(db, symbol=symbol, timeframe=timeframe),
        "lessons": lessons(db, symbol=symbol, timeframe=timeframe),
        "prompt": prompt_block(db, symbol, timeframe) if symbol and timeframe else None,
        "min_validated": MIN_VALIDATED,
    }
