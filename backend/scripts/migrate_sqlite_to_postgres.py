"""Copy the SQLite desk database into PostgreSQL (Neon).

    python scripts/migrate_sqlite_to_postgres.py [--source data/desk.db] [--reset]

The target comes from ``SPT_DATABASE_URL`` (set it in backend/.env). The script
creates any missing tables first with the same ``init_db`` the app uses, then
copies every table in foreign-key order inside one transaction. It refuses to
run into a target that already has rows unless ``--reset`` is given, in which
case the target tables are emptied (TRUNCATE … CASCADE) before the copy.

Read-only on the source: the SQLite file is opened through SQLAlchemy without
any write. Keep it as the backup after the move.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, insert, inspect, select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import models  # noqa: F401  (register tables)
from app.core.db import Base, init_db
from app.core.db import engine as target_engine
from app.engines import learning_models  # noqa: F401


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=str(Path(__file__).resolve().parents[1] / "data" / "desk.db"))
    parser.add_argument("--reset", action="store_true", help="empty the target tables before copying")
    args = parser.parse_args()

    source_path = Path(args.source).resolve()
    if not source_path.exists():
        print(f"source not found: {source_path}")
        return 1

    target_name = target_engine.dialect.name
    if target_name == "sqlite":
        print("SPT_DATABASE_URL is still SQLite — point it at PostgreSQL first.")
        return 1
    print(f"source : {source_path}")
    print(f"target : {target_name} @ {target_engine.url.host}/{target_engine.url.database}")

    source_engine = create_engine(f"sqlite:///{source_path.as_posix()}", future=True)
    tables = list(Base.metadata.sorted_tables)

    init_db()

    src_insp = inspect(source_engine)
    with source_engine.connect() as src:
        source_tables = {
            row[0] for row in src.exec_driver_sql("select name from sqlite_master where type='table'")
        }
        orphans = sorted(source_tables - {t.name for t in tables} - {"sqlite_sequence"})
        if orphans:
            print(f"skipping tables not in the models: {', '.join(orphans)}")

        rows: dict[str, list[dict]] = {}
        for table in tables:
            if table.name not in source_tables:
                print(f"  {table.name:18} absent in source — skipped")
                continue
            # The SQLite file can be older than the models (columns the app only
            # adds on SQLite through _ADDED_COLUMNS). Select what exists; the
            # target falls back to the column default or NULL for the rest.
            have = {col["name"] for col in src_insp.get_columns(table.name)}
            missing = [c.name for c in table.columns if c.name not in have]
            if missing:
                print(f"  {table.name:18} source lacks {', '.join(missing)} — left to default")
            cols = [c for c in table.columns if c.name in have]
            rows[table.name] = [dict(r._mapping) for r in src.execute(select(*cols))]

    with target_engine.begin() as dst:
        non_empty = [
            t.name
            for t in tables
            if t.name in rows and (dst.scalar(select(func.count()).select_from(t)) or 0) > 0
        ]
        if non_empty and not args.reset:
            print("target already has rows in: " + ", ".join(non_empty))
            print("re-run with --reset to replace them.")
            return 1
        if non_empty:
            dst.execute(text("TRUNCATE " + ", ".join(f'"{n}"' for n in non_empty) + " CASCADE"))

        for table in tables:
            batch = rows.get(table.name)
            if not batch:
                continue
            dst.execute(insert(table), batch)

        # The rows arrived with their explicit ids, so every SERIAL/BIGSERIAL
        # sequence is still at 1 — the next insert would collide with row 1.
        # Move each sequence to max(id) + 1 (1 for an empty table).
        for table in tables:
            pk = list(table.primary_key.columns)
            if len(pk) != 1 or table.name not in rows:
                continue
            column = pk[0]
            sequence = dst.scalar(
                text("select pg_get_serial_sequence(:t, :c)"),
                {"t": table.name, "c": column.name},
            )
            if sequence:
                dst.execute(
                    text(
                        f"select setval('{sequence}', "
                        f'coalesce((select max("{column.name}") from "{table.name}"), 0) + 1, false)'
                    )
                )

    # Verify: same count on both sides, table by table.
    mismatch = 0
    with source_engine.connect() as src, target_engine.connect() as dst:
        for table in tables:
            if table.name not in rows:
                continue
            a = src.scalar(select(func.count()).select_from(table)) or 0
            b = dst.scalar(select(func.count()).select_from(table)) or 0
            flag = "ok" if a == b else "MISMATCH"
            if a != b:
                mismatch += 1
            print(f"  {table.name:18} {a:6} -> {b:6}  {flag}")
    total = sum(len(v) for v in rows.values())
    print(f"copied {total} rows across {sum(1 for v in rows.values() if v)} tables; mismatches: {mismatch}")
    return 0 if mismatch == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
