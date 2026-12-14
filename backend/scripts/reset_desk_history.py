"""Purge desk history so the record starts clean under the current engine.

Old cards and signals were published by an earlier engine revision (the one whose
stops were derived from a mismatched price scale), so they can never be graded
fairly. This removes cards, card events, signals and trades for one account — or
for every account with `--all`.

Dry run by default; nothing is deleted until `--yes` is passed:

    PYTHONPATH=. .venv/Scripts/python.exe scripts/reset_desk_history.py --email demo@desk.local
    PYTHONPATH=. .venv/Scripts/python.exe scripts/reset_desk_history.py --email demo@desk.local --yes
    PYTHONPATH=. .venv/Scripts/python.exe scripts/reset_desk_history.py --all --yes
"""

from __future__ import annotations

import argparse

from sqlalchemy import delete, func, select

from app.core.db import SessionLocal
from app.models import Card, CardEvent, Signal, Trade, User


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", help="account to clear")
    parser.add_argument("--all", action="store_true", help="clear every account")
    parser.add_argument("--yes", action="store_true", help="actually delete (default is a dry run)")
    args = parser.parse_args()

    if not args.email and not args.all:
        parser.error("pass --email or --all")

    with SessionLocal() as db:
        if args.all:
            user_ids = list(db.scalars(select(User.id)).all())
            label = "every account"
        else:
            user = db.scalar(select(User).where(User.email == args.email))
            if user is None:
                parser.error(f"no account with email {args.email}")
            user_ids = [user.id]
            label = args.email

        cards = db.scalar(select(func.count()).select_from(Card).where(Card.user_id.in_(user_ids))) or 0
        events = (
            db.scalar(
                select(func.count())
                .select_from(CardEvent)
                .join(Card, CardEvent.card_id == Card.id)
                .where(Card.user_id.in_(user_ids))
            )
            or 0
        )
        signals = db.scalar(select(func.count()).select_from(Signal).where(Signal.user_id.in_(user_ids))) or 0
        trades = db.scalar(select(func.count()).select_from(Trade).where(Trade.user_id.in_(user_ids))) or 0

        print(f"{label}: {cards} cards, {events} card events, {signals} signals, {trades} trades")
        if not args.yes:
            print("dry run — re-run with --yes to delete")
            return

        db.execute(
            delete(CardEvent).where(CardEvent.card_id.in_(select(Card.id).where(Card.user_id.in_(user_ids))))
        )
        db.execute(delete(Card).where(Card.user_id.in_(user_ids)))
        db.execute(delete(Signal).where(Signal.user_id.in_(user_ids)))
        db.execute(delete(Trade).where(Trade.user_id.in_(user_ids)))
        db.commit()
        print("deleted")


if __name__ == "__main__":
    main()
