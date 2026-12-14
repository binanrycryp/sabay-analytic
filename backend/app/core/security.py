"""Password hashing and opaque session tokens.

* Passwords: scrypt (n=2**14, r=8, p=1) with a 16-byte salt, constant-time compare.
* Session tokens: 32 random bytes, stored only as SHA-256, so the database never
  holds a usable credential.
* Auth accepts either the HttpOnly cookie or an ``Authorization: Bearer`` header,
  which keeps browser use and machine use on the same code path.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from app.core.config import settings
from app.core.timeutil import now_ms

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 64}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${key.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, key_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    salt = bytes.fromhex(salt_hex)
    expected = bytes.fromhex(key_hex)
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return hmac.compare_digest(actual, expected)


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(9)}"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_expiry_ms() -> int:
    return now_ms() + settings.session_days * 86_400_000
