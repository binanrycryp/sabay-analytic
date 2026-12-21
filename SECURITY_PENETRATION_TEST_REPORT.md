# SABAY ANALYTICS — Security Penetration Test Report

- Date: 2026-12-18 (GMT+7)
- **Updated through Phase 4** (Phase 2: F-09, F-11, F-14, F-16, N-07; Phase 3:
  F-17, F-15, N-02, N-03, N-05, N-06; Phase 4: strict nonce CSP, F-18 audit trail,
  F-19 password policy, F-20 body-size limit). See `SECURITY_REMEDIATION_PHASE_2.md`,
  `-3.md`, `-4.md`. Statuses below reflect the final state.
- Target: `C:\Users\ASUS\sabay` — **local development repository** (FastAPI backend + Next.js frontend + SQLite/PostgreSQL)
- Authorization: project-owner instruction in this session; scope = local code, isolated test database, dedicated test accounts, read-only inspection of the local dev server.
- Historical baseline (preserved, not overwritten): `SECURITY_AUDIT_REPORT.md`

> This report is not a claim that SABAY ANALYTICS is 100 % secure. It records
> what was tested, how, what was found, what was fixed and retested, and what
> remains open or untested.

---

## 1. Scope and target environment

| Aspect | Value |
|---|---|
| Backend | FastAPI (`backend/app`), 14 API modules, **135 route handlers**, SQLAlchemy 2 ORM, SQLite default / PostgreSQL (`SPT_DATABASE_URL`) |
| Frontend | Next.js App Router (`homepage/src/app`): `(app)` — admin, alerts, backtest, chart, chart-analyzer, dashboard, news, news-signals, profile, settings, signals, subscription, terminal; `(marketing)` — about, contact, features, legal, pricing; login / register |
| Dynamic tests | `fastapi.testclient.TestClient` against a **throw-away SQLite file** created per pytest run (`tests/conftest.py`), dedicated accounts `*@desk.test`, mocked Google configuration |
| Live dev probes | **read-only** `curl` against `http://127.0.0.1:8000/api/v1/health`, `/docs`, `/openapi.json` and `http://localhost:3100/login` headers. No write request was sent to the dev database |
| Out of scope / prohibited | production data, real user accounts (`sabay@gmail.com`, `chhengmengsithy@gmail.com`), third-party services (Google, LLM providers, Neon), destructive DB operations, brute force, DoS, malware |

Test accounts used were the ephemeral `@desk.test` accounts created by the pytest
fixtures; the dev database was not modified by any attack payload.

---

## 2. Attack surface inventory

### 2.1 HTTP API (prefix `/api/v1`)

| Module | Surface |
|---|---|
| `auth` | register, login (per-address + per-email throttle), logout, `/me` |
| `google` | OAuth status/start/callback/exchange (HMAC-signed state cookie, one-time handoff ticket) |
| `desk` | desk state, card/plan flows, analyzer jobs (`_ANALYZER_JOBS`) |
| `trading` | signals (read/sweep), trades (list/create/patch/delete), performance, journal, alerts, track-record |
| `content` | news, translations, annotations |
| `account` | profile, usage, settings, billing (plans/checkout/confirm/current), promo (trial + referral), telegram, account export/delete |
| `meta` | health, symbol metadata |
| `engines` | strategies catalogue, learning lessons/signals/outcome/investigate, proposals |
| `charts` | chart annotations, snapshot upload / vision analysis (base64 JSON — no multipart upload) |
| `agents` | agents analyse, panel, history |
| `markets` | quotes, analyse, ask, panel, best-setup, news analyse, biquote status, **SSE `/markets/stream`** |
| `market_data` | SMDI provider data (REST) |
| `admin` | overview, users list / patch / CSV export, plan catalogue — `AdminUser` dependency |
| `strategies` | strategy metadata |

### 2.2 Other surfaces

- **Payment / subscription**: `billing/checkout` → `billing/confirm` (demo confirm, now 403 in `SPT_ENV=prod`), `/promo/trial`, `/promo/referral`.
- **AI / LLM**: `markets/ask|analyze|panel|best-setup|news/analyze`, `agents/analyze|panel`, `charts` vision read, desk LLM read, chat. Provider keys live only in `backend/.env` (untracked); never returned by any endpoint.
- **Background jobs**: analyzer job + panel job (in-memory dicts polled by id), hourly plan-expiry sweep, alerts sweep, signal sweep, notifications.
- **WebSocket**: none in the backend API. Real-time ticks use **SSE** (`GET /api/v1/markets/stream`, public market data).
- **File input**: vision chart images arrive as base64 JSON fields, never written to disk.
- **Browser storage**: session is an HttpOnly cookie (`spt_session`, SameSite=Lax, Secure in prod); no credentials are kept in `localStorage`/`sessionStorage`.
- **Secrets / config**: `backend/.env` (untracked, git-ignored) — `LLM_*`, `SPT_GOOGLE_*`, `SPT_TELEGRAM_BOT_TOKEN`, `SPT_DATABASE_URL`, `SPT_COOKIE_SECURE`, `SPT_FRONTEND_URL`, `SPT_CORS_ORIGINS`, `SPT_TRUST_PROXY_HEADERS`; `render.yaml` declares non-secret vars only.

---

## 3. Methodology and tools

1. **Baseline review** — read `SECURITY_AUDIT_REPORT.md`, source of auth/authz, routers, models, config, tests, CI/deploy files (`render.yaml`, `.github/workflows`).
2. **Source-first attack review** — every finding below was confirmed against code, not inferred from a tool.
3. **Dynamic testing on the isolated test DB**
   - `backend/tests/test_security_probes.py` — 13 safe probes (auth boundary, logout replay, cookie flags, password storage, SQLi login + admin search, BFLA admin endpoints, IDOR trades/journal/alerts, mass assignment, CORS, health disclosure, XSS-as-JSON).
   - `backend/tests/test_security_fixes.py` — 17 regression tests for F-01…F-13 (incl. F-02 concurrency test with 6 threads).
   - `backend/tests/test_google_auth.py` — 17 OAuth state/ticket/redirect tests.
4. **Static analysis** — `bandit 1.9.4 -r app` (46 677 LOC) and `ruff check`.
5. **Dependency audit** — `pip-audit 2.10.1 -r requirements.txt`, `npm audit --omit=dev` (frontend).
6. **Live read-only header/endpoint check** — `curl -D -` against local frontend and backend.

Tools requested but **not available**: OWASP ZAP, Burp Suite Community, Semgrep, Docker. Bandit and pip-audit were installed into the local venv for this test; ZAP/Burp/Semgrep were not installed — documented in `SECURITY_TEST_COVERAGE.md` rather than reported as passed.

---

## 4. Findings

Severity is the audit's qualitative rating; CVSS v3.1 values are **indicative
estimates** (context: internet-facing web app, authenticated cookie sessions).

### 4.1 Previously reported (F-01 … F-16)

| ID | Severity (indicative CVSS) | Finding | Status |
|---|---|---|---|
| **F-01** | High (≈8.1) | Google OAuth redirect base taken from `Origin`/`Referer` → one-time handoff ticket redirects to attacker origin → account takeover | **FIXED · RETESTED — PASS** |
| **F-02** | High (≈7.1) | `POST /promo/referral` incremented the caller's own counter ×30 → any Free account became Premium ("vip") | **FIXED · RETESTED — PASS** |
| **F-03** | Medium (≈5.4) | Trial set no `plan_expires_at`; `Subscription.expires_at` never enforced → expiring plans stayed active | **FIXED · RETESTED — PASS** |
| **F-04** | Medium (≈6.5) | `billing/confirm` accepted a self-confirmed reference with no payment verification | **FIXED (prod) · RETESTED — PASS**; dev/demo flow stays by design |
| **F-05** | Medium (≈5.3) | Anonymous `GET /agents/history` returned every user's `AgentRead` (`user_id is None` skipped the filter) | **FIXED · RETESTED — PASS** |
| **F-06** | Medium (≈6.5) | Any user could write global engine lessons (prompt-memory poisoning) and overwrite any `EngineSignal` outcome | **FIXED · RETESTED — PASS** |
| **F-07** | Medium (≈5.3) | `/markets/ask` had no rate limit; anonymous LLM traffic shared the signed-in buckets | **FIXED · RETESTED — PASS** |
| **F-08** | Medium (≈5.3) | Rate limit keyed on the proxy IP (`request.client.host`) → one shared login bucket behind Next/Vercel | **PARTIALLY FIXED** — code complete (`client_ip()` + `SPT_TRUST_PROXY_HEADERS` + per-email login throttle), **needs `SPT_TRUST_PROXY_HEADERS=1` on Render** |
| **F-09** | Medium (≈6.1) | No e-mail verification; Google identity linked by e-mail (pre-hijack / takeover of an unverified password account); also weakens the referral threshold | **FIXED · RETESTED — PASS** (Phase 2: code verification flow, Google link rules + connect mode, trial/referral gates; 7 tests) |
| **F-10** | Low (≈3.1) | Analyzer/panel job polling had no ownership check | **FIXED · RETESTED — PASS** |
| **F-11** | Low (≈4.3) | State-changing GETs (`GET /promo` creates a referral row; annotation explain; learning-memory refresh; signal sweep) | **FIXED · RETESTED — PASS** (Phase 2: POST explain, POST memory refresh, read-only promo + `POST /promo/code`; 3 tests) |
| **F-12** | Low (≈3.5) | Admin CSV export: cell values starting `= + - @` could execute in a spreadsheet | **FIXED · RETESTED — PASS** |
| **F-13** | Low (≈3.7) | Vision `READING_SYSTEM` prompt lacked the "image is untrusted data" instruction present in `skills.py` | **FIXED · RETESTED — PASS** |
| **F-14** | Info/Low | No CSP on the frontend; `/docs` + `/openapi.json` public; job error messages echo exceptions; no security headers on API responses | **FIXED (baseline CSP) · RETESTED — PASS** (Phase 2: docs off in prod, API headers, generic job errors, WS origin check, frontend CSP; nonce CSP is the follow-up) |
| **F-15** | Info/Low | Python deps unpinned (`>=`), no dependency audit in CI | **OPEN** (audit run manually — see 4.2) |
| **F-16** | Info/Low | Quota check-then-act in `charge_credits` | **FIXED · RETESTED — PASS** (Phase 2: atomic conditional UPDATE ×4; 8-thread concurrency test) |

### 4.1b Phase 3 finding (new)

| ID | Severity | Finding | Status |
|---|---|---|---|
| **F-17** | High in a live deployment | Boot seed created `demo@desk.local / demo1234` (password published in README/DEPLOY) on the premium plan in **production** too, and printed the password to the boot log | **FIXED · RETESTED — PASS** (Phase 3): seed off in prod unless `SPT_SEED_DEMO=1`; public default password never used in prod; existing demo login locked on next boot unless `SPT_DEMO_PASSWORD` is set |

### 4.2 New observations from this round's tooling

| ID | Severity | Observation | Evidence | Recommendation |
|---|---|---|---|---|
| **N-01** | Medium | `orjson 3.13.0` (transitive dep of `pysignalr` for the Biquote feed) has 4 published advisories with **no fixed version yet**: `PYSEC-2026-4403`, `-4404`, `-4405`, `-4406` (memory/buffer handling in `loads`/`dumps`). Sabay's own code does not call `orjson`. | `pip-audit -r requirements.txt` | Track upstream `pysignalr`/`orjson`; pin a fixed release when published; no code change possible today |
| **N-02** | High (frontend dep) | `zod ^3.25.76` — advisory `GHSA-mrhx-c7xc-m3w5` (oversized constrained collections can exhaust memory while validating). Fix is `zod@4.6.7`, a **breaking major bump**. | `npm audit --omit=dev` | Needs approval for the zod 3→4 migration; expose only client-side schemas if feasible |
| **N-03** | Low | RSS/news XML parsed with `xml.etree.ElementTree.fromstring` (bandit B314) — entity-expansion DoS possible from a malicious feed (no external entity resolution in modern Python) | bandit `app/services/news.py:219` | Replace with `defusedxml.ElementTree` or `feedparser` |
| **N-04** | Info | `hashlib.sha1` used only as an in-memory cache key (chart-read vision cache, intel, news, snapshot, translate). Bandit B324 rates it High, but it is not a security hash. | bandit 5× B324 | Add `usedforsecurity=False` to silence, or keep as accepted risk |
| **N-05** | Low | `urlopen` in `positioning.py` / `sentiment.py` (bandit B310) fetch fixed provider URLs — no user-controlled URL parameter found, so no SSRF path identified | bandit B310 | Add scheme assertion (`https`) as defence in depth |
| **N-06** | Low | Anonymous SSE `/api/v1/markets/stream` holds a server task per open connection (public market data, no user data) | source review `markets.py:680` | Reverse-proxy concurrency limits; optional per-IP connect limit |
| **N-07** | Info | `X-Powered-By: Next.js` header present on the frontend | live `curl -D -` | **FIXED** in Phase 2 (`poweredByHeader: false`; header absent live) |

### 4.3 Confirmed vs unverified

- **Confirmed by source + dynamic test (isolated DB)**: F-01, F-02, F-03, F-04 (dev path + prod gate code), F-05, F-06, F-07 (bucket logic), F-08 (unit), F-10, F-12, F-13, **F-09, F-11, F-14, F-16 (Phase 2)**.
- **Confirmed by source + read-only live check**: F-14 (headers, `/docs`).
- **Confirmed by source, not dynamically exploited**: F-15, N-01…N-06 (N-07 fixed in Phase 2).
- **Not reproducible / could not be exercised in this environment**: real Google consent flow (mocked), real payment provider (demo flow), real LLM provider prompt-injection runs (covered by existing unit tests in `tests/engines/test_llm.py` / `test_vision.py` with mocked models), production proxy behaviour (Vercel → Render) — see limitations.

---

## 5. Safe reproduction evidence (non-destructive)

| Finding | Safe PoC | Result |
|---|---|---|
| F-01 | `GET /api/v1/auth/google/start` with `Origin: https://evil.example` and `Referer: https://evil.example/x` (unconfigured provider, test DB) | 302 to `<frontend_url>/login?error=…` — **no evil origin anywhere**, state cookie has no origin field |
| F-01 | Callback with `Origin/Referer: https://evil.example` **and** a legacy state cookie carrying the old `o` field | redirect stays on `frontend_url` |
| F-02 | 30× `POST /api/v1/promo/referral {"code": <own code>}` | all `400`, account stays `free` |
| F-02 | 6 concurrent POSTs from one referred account | all 200, counted signups = 1 |
| F-02 | 29 distinct accounts + 1 → reward; downgrade; + 1 more | reward paid once → `premium`; second claim `rewarded=false` |
| F-05 | anonymous `GET /api/v1/agents/history?limit=5` | only `user_id IS NULL` rows returned (verified live against the dev server: returned ids match the null-owner rows exactly) |
| F-06 | normal user `POST /api/v1/engines/learning/lessons` | `403` |
| F-10 | second user polls another user's analyzer/panel job id | `404` / `unknown_job` |
| BFLA | normal user calls 5 admin endpoints | all `403` |
| IDOR | user B reads/patches/deletes user A's trade, alert, journal | list scoped, mutations `404` |
| Mass assignment | `PATCH /api/v1/profile {"plan":"premium","is_admin":true}` | ignored; plan and `is_admin` unchanged |
| SQLi | login with `' OR 1=1 --@desk.test`; admin user search `q=' OR '1'='1` | `401/400/422`; admin search returns `[]` |
| Session | replay cookie after `POST /auth/logout` | `401`; cookie is `HttpOnly; SameSite=Lax`; DB stores only a token hash |
| CORS | preflight with `Origin: https://evil-attacker.example` | no `Access-Control-Allow-Origin` for that origin |
| Headers | live frontend `GET /login` | nosniff, X-Frame-Options `SAMEORIGIN`, Referrer-Policy `strict-origin-when-cross-origin`, Permissions-Policy, COOP, HSTS, **Content-Security-Policy** (Phase 2), no `X-Powered-By` |
| Backend headers | live `GET /api/v1/health` | `x-content-type-options: nosniff`, `referrer-policy: no-referrer`, `x-frame-options: DENY` (Phase 2) |
| CSP in a real browser | headless Chrome, `/login` → sign in → `/dashboard` | no console `Refused to …` CSP errors, no page errors, no 5xx (Phase 2) |
| Email verification (F-09) | register → `/auth/verify/send` → wrong code 400 → right code 200 → `/me` verified | works in test env (debug_code) and is asserted in 7 regression tests |

---

## 6. Business impact summary

- **F-01** could have allowed full account takeover (session for any account that completed Google sign-in via a crafted start link), exposing personal trading data, journal notes, alerts and account actions.
- **F-02** allowed unlimited self-service upgrade to the top plan, bypassing billing and affecting revenue and plan-limit enforcement.
- **F-03/F-04** let expired or unpaid periods keep paid entitlements; **F-04** is gated in prod now.
- **F-05** leaked other traders' AI analysis history (symbols, questions, verdicts) to anonymous callers.
- **F-06** allowed prompt-memory poisoning of every user's LLM context and falsifying engine signal outcomes.
- **F-07/F-08** enabled resource exhaustion of the LLM budget and a shared login throttle behind the proxy.
- **F-15/N-01/N-02** are supply-chain risks; none are known-exploited against Sabay today, but `orjson` has no patched release yet.

---

## 7. Testing limitations

1. No OWASP ZAP / Burp / Semgrep available; dynamic testing is pytest-driven (TestClient) + read-only curl, not a browser-driven exploit run.
2. No browser automation was run for DOM XSS; the frontend renders user content through React (escaped), and the only `dangerouslySetInnerHTML` uses are static theme scripts (`src/app/layout.tsx`), confirmed by grep.
3. Live dev server was not attacked with writes (its database holds the owner's real accounts). All write-path PoCs ran on the isolated test DB.
4. Real Google OAuth, payment gateway and LLM providers were mocked; prompt-injection resistance relies on source review + the existing mocked unit tests.
5. Proxy behaviour (Vercel → Render) cannot be exercised locally; F-08 is verified by unit test of `client_ip()` only.
6. The working tree contains concurrent uncommitted work from another session; line numbers can shift. Findings were re-verified against current file contents at test time.
