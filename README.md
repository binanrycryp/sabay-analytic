# SABAY Analytics

[![CI](https://github.com/chhengmengsithy-blip/Sabay-analytic/actions/workflows/ci.yml/badge.svg)](https://github.com/chhengmengsithy-blip/Sabay-analytic/actions/workflows/ci.yml)

Market-intelligence desk for a discretionary trader: a deterministic analysis
engine, a plan lifecycle with server-enforced rules, live provider data, and a
web terminal on top of it.

Two processes, one machine, no containers:

| Process | Stack | Port | Entry |
|---|---|---|---|
| **Desk API** | FastAPI + SQLAlchemy + SQLite | `8000` | `backend/` |
| **Web app** | Next 16 (App Router, React 19) | `3100` | `homepage/` |

The website proxies `/api/desk/*` → `http://127.0.0.1:8000/api/v1/*`
(`homepage/next.config.mjs`), so the browser stays same-origin and the HttpOnly
session cookie is first-party.

> There is **no order execution anywhere.** No broker connection, no order
> ticket. The system ends where the decision begins.

---

## Quick start

### Requirements

- **Python 3.12** (backend)
- **Node.js 20.9+** (Next 16; verified on Node 26)
- Git Bash / PowerShell / any POSIX shell

### 1. Backend — Desk API

```bash
cd backend
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install --index-url https://pypi.org/simple -r requirements.txt
cp .env.example .env            # optional; see "Configuration" below
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

On macOS/Linux use `.venv/bin/python`. Convenience wrappers exist:
`backend/run.sh`, `backend/run.ps1`.

- API: <http://127.0.0.1:8000/api/v1>
- Swagger: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/api/v1/health>

The database is chosen by `SPT_DATABASE_URL` in `backend/.env`: unset, it is the
SQLite file `backend/data/desk.db`, created with its schema on first boot. Set
it to `postgresql+psycopg://…` to run on PostgreSQL (Neon) — see
[`backend/README.md`](backend/README.md#database) for the migration script and
the branch layout (`main` keeps the real data, `dev` is where local work
points). Either way the demo account is seeded with 30 days of record.

### 2. Frontend — web app

```bash
cd homepage
npm install
npm run dev          # http://localhost:3100
```

Other scripts: `npm run build`, `npm run start` (production, uses `.next/`),
`npm run serve` (build then start), `npm run typecheck`.
Dev writes `.next-dev/` and production writes `.next/`, so both can run at once.

### 3. Sign in

Open <http://localhost:3100/login> — demo account **`demo@desk.local` / `demo1234`** (VIP).

### Start everything at once (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File ops\start-all.ps1
powershell -ExecutionPolicy Bypass -File ops\health.ps1      # probe both ports
powershell -ExecutionPolicy Bypass -File ops\stop-all.ps1
```

See [`ops/README.md`](ops/README.md) for log locations and the watchdog.

---

## Repository layout

```
backend/            Desk API (FastAPI)
  app/
    api/            HTTP routers (auth, desk, trading, content, account, meta)
    core/           config, db, deps, errors, security, time buckets
    services/       engine, plans, usage, grading, feed, news, alerts, agent
    engines/        14-engine library + LLM analyst panel + PublishGate
    smdi/           streaming market-data layer (adapters, candles, store)
    strategies/     22-strategy catalog and regime routing
    data/           runtime snapshots (gitignored)
  tests/            engine, lifecycle, grading, billing, smdi, strategies
  docs/engine/      engine architecture, catalogs, contracts, limitations
  scripts/          verification and operator scripts

homepage/           Next 16 web app
  src/app/          (marketing) pages, (app) desk modules, api/desk proxy routes
  src/components/   desk, terminal, marketing, auth, theme
  src/lib/          typed API client, hooks, chart theme
  src/styles/       design tokens (dark + light) and desk chrome
  .audit/           contrast, a11y, overflow and focus audits
  scripts/          headless-Chrome verification scripts

docs/               product, plan-limit, market-data and UX documentation
ops/                start/stop/health/watchdog scripts for 24/7 local operation
shots/              reference screenshots used in the docs
artifacts/          saved visual artifacts (browsable index.html)
```

---

## Configuration

Backend settings live in `backend/.env` (gitignored). Copy the template first:

```bash
cp backend/.env.example backend/.env
```

Everything has a working default, so an empty file still boots. Groups that
matter:

| Prefix | Purpose |
|---|---|
| `SPT_*` | app: env, session lifetime, cookie flags, CORS origins, frontend URL |
| `SPT_GOOGLE_*` | Google sign-in (disabled while unset) |
| `LLM_*` | analyst-panel providers (Cloudflare, xKiro, NVIDIA NIM, Blaze, Groq) |
| `SPT_SMDI_*` | streaming market data (autostart, staleness thresholds) |
| `SPT_ALPACA_*`, `SPT_TWELVE_*`, `SPT_TELEGRAM_*` | optional providers and alert delivery |

Frontend: `SPT_API_URL` overrides the API origin the proxy targets (defaults to
`http://127.0.0.1:8000`); `SPT_DIST_DIR` picks the build directory.

**Keys are never committed.** `.env` is gitignored and `.env.example` holds only
empty placeholders. No endpoint, log or error message echoes a key.

---

## Rules the backend enforces

The product rules live in the server, not in the UI copy:

- one card per symbol + timeframe + candle (unique index)
- a `PLAN` costs no daily signal; only `LIVE BUY/SELL` does
- `PLAN → LIVE` needs a successful re-check; 3 automatic re-checks per card per day
- reward/risk below 1:1.35 is refused with a reason
- stops are clamped into per-symbol bands (10–15 USD on gold, 10–15 pips on FX,
  60–120 points on NAS100, 0.25–0.45 % on crypto)
- entries pause 30 min before / 25 min after a release
- three stop-outs on a symbol in 2h pause new plans
- only filled **and** closed results count; a bar touching both stop and target
  counts as the stop
- provider failures return `unavailable` — never a fabricated price

Full table with per-endpoint behaviour: [`docs/upgrade/PLAN-LIMITS.md`](docs/upgrade/PLAN-LIMITS.md).

---

## Market data and news

Key-free public providers, cached and rate-limited, with honest failure states:

| Symbol | Provider |
|---|---|
| XAUUSD | Biquote (live tick + SignalR → SSE) |
| BTCUSDT / ETHUSDT | Binance mirror |
| EURUSD / GBPUSD / NAS100 / USO | Yahoo Finance |

Candles are cached 45 s, quotes 8 s, failed providers back off 12 s, and forming
bars are dropped so every candle is a closed one. Headlines come from public
newsroom RSS plus the TradingView economic calendar; a headline without a
parseable publication time is dropped.

Details: [`backend/docs/engine/BIQUOTE_ADAPTER.md`](backend/docs/engine/BIQUOTE_ADAPTER.md),
[`backend/docs/MARKET_DATA_IMPLEMENTATION_PROGRESS.md`](backend/docs/MARKET_DATA_IMPLEMENTATION_PROGRESS.md).

---

## Testing and verification

CI runs on every push and pull request to `main`
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

| Job | Steps |
|---|---|
| **Backend** | `ruff check`, `mypy`, `pytest` (Python 3.12) |
| **Frontend** | `npm run typecheck`, `npm run build` (Node 22) |

The suite is offline-safe — providers are mocked with recorded payloads — so CI
needs no secrets. Run the same checks locally:

```bash
cd backend
.venv/Scripts/python.exe -m pytest                      # full suite
.venv/Scripts/python.exe scripts/final_verification.py  # engines end-to-end
.venv/Scripts/python.exe scripts/llm_check.py           # provider reachability
ruff check app/engines app/api/engines.py tests/engines
mypy app/engines app/api/engines.py
```

```bash
cd homepage
npm run typecheck
npm run audit:contrast     # every route, both themes
npm run audit:a11y
npm run audit:overflow
node scripts/verify-terminal.mjs   # chart, card and badge, headless
```

---

## Deeper docs

| Topic | File |
|---|---|
| **How the whole platform works** (flows, pages, engines, what the LLMs do) | [`docs/HOW-SABAY-WORKS.md`](docs/HOW-SABAY-WORKS.md) |
| Deploy for free (Neon + Render + Vercel) | [`DEPLOY.md`](DEPLOY.md) |
| API reference and all backend services | [`backend/README.md`](backend/README.md) |
| Web app routes, data flow, theming | [`homepage/README.md`](homepage/README.md) |
| Engine architecture and contracts | [`backend/docs/engine/`](backend/docs/engine) |
| Plan limits and charging points | [`docs/upgrade/PLAN-LIMITS.md`](docs/upgrade/PLAN-LIMITS.md) |
| Market-data implementation status | [`docs/market-data/`](docs/market-data) |
| 24/7 local operation | [`ops/README.md`](ops/README.md) |

---

## Repository hygiene

Only source, tests, docs, configuration and small public assets are tracked
(~850 files). Generated or local-only content is ignored by the root
[`.gitignore`](.gitignore) and must stay out of git:

`node_modules/`, `.next/`, `.next-dev/`, `.next-prod/`, `.venv/`,
`__pycache__/`, `*.db`, `logs/`, `backups/`, `archive/`, `.env`,
`homepage/shots/`, `docs/ux-visual/pages/`

A fresh clone therefore needs `npm install` and a Python venv before it runs.
Line endings are normalised by [`.gitattributes`](.gitattributes).

---

## License

Private project. All rights reserved.
