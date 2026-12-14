"""Start the desk API with the event loop Windows can actually keep alive.

Why this exists: on Windows, uvicorn defaults to the Proactor event loop, whose
accept() path raises ``OSError: [WinError 64] The specified network name is no
longer available`` when a client drops a connection mid-handshake (a closed tab, a
killed browser, a cancelled request). That exception is raised inside the loop's
accept coroutine, so the process keeps the port open but stops accepting — every
later request sees ECONNREFUSED until the server is restarted.

The Selector policy does not have that failure mode and this app spawns no
subprocesses, so nothing is lost. Everything else is plain uvicorn.

    python run_server.py            # 127.0.0.1:8000
    python run_server.py --port 8001
"""

from __future__ import annotations

import argparse
import asyncio
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the SABAY desk API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="reload on file changes (development)")
    args = parser.parse_args()

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        loop="asyncio",
        log_level="info",
        timeout_keep_alive=75,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
