"""Write Google OAuth credentials into ``backend/.env``, safely.

The client ID and secret can only be created in the Google Cloud console, so
this exists to make the hand-off one step instead of a manual .env edit: it
validates the ID shape, updates the two keys in place (keeping the rest of the
file byte-for-byte), and prints the exact redirect URI Google must be given.

    .venv/Scripts/python.exe scripts/set_google_oauth.py
    ... --client-id ...apps.googleusercontent.com --client-secret ...

The secret is read with getpass when not passed on the command line, so it
does not land in the shell history.
"""

from __future__ import annotations

import argparse
import getpass
import re
import sys
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
CLIENT_ID_RE = re.compile(r"^[0-9A-Za-z_-]{10,}\.apps\.googleusercontent\.com$")
KEY_ID = "SPT_GOOGLE_CLIENT_ID"
KEY_SECRET = "SPT_GOOGLE_CLIENT_SECRET"
KEY_REDIRECT = "SPT_GOOGLE_REDIRECT_URI"
DEFAULT_FRONTEND = "http://localhost:3100"


def _read_env(path: Path) -> list[str]:
    if not path.exists():
        raise SystemExit(f"{path} does not exist - copy .env.example to .env first.")
    return path.read_text(encoding="utf-8").splitlines()


def _set(lines: list[str], key: str, value: str) -> list[str]:
    """Replace the first `KEY=` line in place, or append one if it is absent."""
    prefix = f"{key}="
    for i, line in enumerate(lines):
        if line.startswith(prefix):
            lines[i] = f"{prefix}{value}"
            return lines
    lines.append(f"{prefix}{value}")
    return lines


def _get(lines: list[str], key: str) -> str:
    prefix = f"{key}="
    for line in lines:
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return ""


def redirect_uri_for(lines: list[str]) -> str:
    explicit = _get(lines, KEY_REDIRECT)
    if explicit:
        return explicit
    frontend = (_get(lines, "SPT_FRONTEND_URL") or DEFAULT_FRONTEND).rstrip("/")
    return f"{frontend}/api/desk/auth/google/callback"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save Google OAuth credentials to backend/.env")
    parser.add_argument("--client-id", help="ends with .apps.googleusercontent.com")
    parser.add_argument("--client-secret", help="GOCSPX-... (prompted when omitted)")
    args = parser.parse_args(argv)

    lines = _read_env(ENV_PATH)

    client_id = (args.client_id or _get(lines, KEY_ID)).strip()
    if not args.client_id:
        client_id = input("Google client ID: ").strip() or client_id
    if not CLIENT_ID_RE.match(client_id):
        print(
            "That does not look like a Web OAuth client ID.\n"
            "Expected something like 1234567890-abc123.apps.googleusercontent.com",
            file=sys.stderr,
        )
        return 2

    secret = (args.client_secret or _get(lines, KEY_SECRET)).strip()
    if not secret:
        secret = getpass.getpass("Google client secret (hidden): ").strip()
    if len(secret) < 10:
        print("That client secret is too short to be real.", file=sys.stderr)
        return 2

    lines = _set(lines, KEY_ID, client_id)
    lines = _set(lines, KEY_SECRET, secret)
    lines = _set(lines, KEY_REDIRECT, redirect_uri_for(lines))
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\nSaved to", ENV_PATH)
    print("Authorized redirect URI to add in Google Cloud Console -> Credentials:")
    print("   ", redirect_uri_for(lines))
    print("\nThen restart the API so it reloads .env:")
    print("    backend/run.ps1        (Windows)")
    print("    backend/run.sh         (macOS / Linux)")
    print("Check it:")
    print("    curl -s http://127.0.0.1:8000/api/v1/auth/google/status")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
