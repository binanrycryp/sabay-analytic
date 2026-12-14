# SABAY ANALYTICS — 24/7 operation on Windows

Two processes, one machine, no container runtime:

| Process | Command | Port | Log |
| --- | --- | --- | --- |
| API (FastAPI + SMDI) | `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | 8000 | `ops\logs\api-YYYYMMDD.log` |
| Web (Next.js production) | `npx next start -p 3100` with `SPT_DIST_DIR=.next-prod` | 3100 | `ops\logs\web-YYYYMMDD.log` |

Everything is local: SQLite (`backend/data/desk.db`), no Redis, no broker.
Measured footprint on the reference laptop is a few hundred MB RSS for both
processes plus the browser that opens the desk.

## Start

```powershell
powershell -ExecutionPolicy Bypass -File ops\start-all.ps1
```

The script builds the frontend only when `ops\.built` is missing or older than
`homepage\src`, starts both processes detached, writes PIDs to `ops\pids.json`,
and appends to a daily log file.

## Check

```powershell
powershell -ExecutionPolicy Bypass -File ops\health.ps1
```

It probes `GET /api/v1/meta/health` and `GET /` on the web port, then prints the
provider table from `/api/v1/market-data/health` so a delayed or unconfigured
provider is visible at a glance. Exit code is non-zero when either process is
down.

## Stop

```powershell
powershell -ExecutionPolicy Bypass -File ops\stop-all.ps1
```

This sends a normal termination (the API's lifespan closes provider sockets and
the SMDI supervisor stops its runners). It does not kill unrelated Python or
Node processes.

## Restart policy

`ops\watch.ps1` runs the pair in a loop:

* **Restart with backoff** on an unexpected exit: 5 s, 10 s, 20 s, 40 s, then
  60 s between attempts.
* **Give up after 5 consecutive failures inside 5 minutes** and write
  `ops\logs\STOPPED.log`. A crash loop is worse than downtime: it hides the real
  error and fills the disk.
* Nothing restarts when `ops\STOP_REQUESTED` exists (created by `stop-all.ps1`).

## Log rotation

`watch.ps1` writes one file per day per process and deletes `ops\logs\*.log`
older than 14 days. There is no compression step; at desk traffic levels a day of
logs is a few hundred kilobytes.

## Windows power settings (required for real 24/7)

```powershell
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 15
powercfg /change disk-timeout-ac 0
```

Also disable "fast startup" if you want a cold boot to actually restart the
network stack, and exempt the machine from aggressive Windows Update restarts
(Active Hours).

## What uptime actually depends on

Laptop uptime is not a property of this code. It depends on mains power and
battery health, cooling, Wi-Fi or Ethernet stability, the ISP, Windows Update
reboots, and provider-side outages. When the machine sleeps, provider sockets
close and the chart falls back to polling; SMDI reconnects with backoff when the
process wakes.

Nothing in the platform promises a fixed latency: Yahoo, Alpaca and Twelve Data
do not guarantee one, so the UI shows the delay instead of hiding it.

## Do not

* Do not run `next dev` on the same port as `next start` — `distDir` is split
  (`.next-dev` vs `.next-prod`) but the port still cannot be shared.
* Do not expose port 8000 to the internet; the web app proxies it same-origin.
* Do not put API keys in `ops\` or in any file that gets committed. They belong
  in `backend\.env` (see `backend\.env.example`).
