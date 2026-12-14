#!/usr/bin/env bash
# Start the desk API (Git Bash / macOS / Linux)
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install --index-url https://pypi.org/simple -r requirements.txt
fi
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
