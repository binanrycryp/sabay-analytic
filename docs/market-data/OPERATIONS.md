# Operations — start, supervise, recover

Tested on Windows 11 with the repo at `C:\Users\ASUS\sabay`.

## Processes

| Process | Command | Port |
|---|---|---|
| Backend (FastAPI + feed warmer) | `cd backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | 8000 |
| Frontend (Next.js production) | `cd homepage && $env:SPT_DIST_DIR=".next-prod"; npm run build; npx next start -p 3100` | 3100 |

`SPT_DIST_DIR` keeps the production build out of the dev server's `.next-dev`
folder. Use the same value for `build` and `start`.

Health checks:

```
curl http://127.0.0.1:8000/api/v1/health
curl http://127.0.0.1:8000/api/v1/markets/diagnostics
curl -o NUL -w "%{http_code}" http://127.0.0.1:3100/terminal
```

`/markets/diagnostics` is the one to watch: it returns the refresh targets, the
per-symbol quote age, cache age, candle status, and whether a circuit breaker is
open.

## Supervision on Windows

Two low-effort options, no new infrastructure:

1. **Task Scheduler (recommended).** Create two tasks, trigger *At startup* and
   *Restart every 1 minute if the task fails*, run whether or not the user is
   logged on, action = the command above, start-in = the repo folder. Tick
   *Stop the task if it runs longer than: Never*.
2. **NSSM** (`nssm install sabay-backend`) if a real service wrapper is wanted.
   Configure `AppExit Default Restart` and a 5 s restart delay.

A small PowerShell starter is in `ops/start-all.ps1`; it starts both processes,
writes logs to `logs/`, and refuses to start a second copy of either.

## Graceful shutdown

`Ctrl+C` to uvicorn runs the lifespan shutdown: the warmer stops and the shared
HTTP client is closed (`feed.stop_warmer()`, `feed.close_client()`). No provider
connection is left dangling, no background thread survives.

## Windows power and network settings (24/7 requirement)

A laptop cannot be a server. If this machine must stay up:

- Settings → System → Power: *Sleep* = **Never** (plugged in) and **Never** (battery
  if it is on mains-backed UPS).
- *Screen off* is fine; *sleep/hibernate* is not.
- Settings → Power → *Additional power settings* → *PCI Express link state power
  management* = Off (prevents network dropouts).
- Ensure the Ethernet/Wi-Fi adapter has *Allow the computer to turn off this device
  to save power* unticked (Device Manager → adapter → Power Management).
- Keep the machine on a UPS and in a ventilated space; thermal throttling shows up
  as frame drops in the UI, not as data errors.
- Network: if the router drops, the feed recovers by itself (backoff + jitter,
  breaker then reset on first success). Nothing needs restarting.

## Log rotation

Logs go to stdout. When supervised by NSSM/Task Scheduler, redirect to
`logs\backend-YYYYMMDD.log` and delete files older than 7 days:

```powershell
Get-ChildItem logs\*.log | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item
```

## Recovery checklist

1. `/markets/diagnostics` shows `data_status: OFFLINE` for one symbol only →
   provider issue for that instrument; other symbols keep updating.
2. All symbols `OFFLINE` and `breaker.open: true` → provider or network outage.
   Wait for the backoff (max 30 s, breaker up to 60 s) or check connectivity.
3. Backend process gone → supervision restarts it; the cache is cold for one
   refresh (≈ 1 s) and the UI shows the previous values as `STALE` until then.
4. Frontend 502 → backend is down or the port changed; check `SPT_API_URL`.
5. Chart frozen but quotes moving → the candle endpoint is failing; check
   `/api/v1/markets/candles?symbol=XAUUSD&timeframe=15m&count=60`.
