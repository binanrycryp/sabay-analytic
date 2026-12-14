"""Create (or repair) the desk's admin account.

Idempotent: run it again and it re-applies the password, the Premium plan and the
admin flag instead of failing on the unique email.

    .venv/Scripts/python.exe scripts/create_admin.py --email you@example.com --password '...'
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import SessionLocal, init_db
from app.core.security import hash_password, new_id
from app.core.timeutil import day_key, now_ms
from app.models import UsageDaily, User, UserSettings


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the desk admin account")
    parser.add_argument("--email", default="sabay@gmail.com")
    parser.add_argument("--password", default="Sithy123$$")
    parser.add_argument("--name", default="Sabay Desk Admin")
    parser.add_argument("--plan", default="premium")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == args.email).one_or_none()
        created = user is None
        if user is None:
            user = User(
                id=new_id("usr"),
                email=args.email,
                name=args.name,
                password_hash=hash_password(args.password),
                plan=args.plan,
                email_verified=True,
                is_admin=True,
                created_at=now_ms(),
            )
            db.add(user)
            db.flush()
            db.add(UserSettings(user_id=user.id, updated_at=now_ms()))
            db.add(UsageDaily(user_id=user.id, day=day_key(now_ms())))
        else:
            user.password_hash = hash_password(args.password)
            user.plan = args.plan
            user.is_admin = True
            user.deleted_at = None
            if db.get(UserSettings, user.id) is None:
                db.add(UserSettings(user_id=user.id, updated_at=now_ms()))
        db.commit()
        print(f"{'created' if created else 'updated'}: {user.email} · plan={user.plan} · admin={user.is_admin}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
