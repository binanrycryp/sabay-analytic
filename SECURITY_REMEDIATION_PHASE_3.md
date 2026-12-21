# SABAY ANALYTICS — Security Remediation, Phase 3 (hardening & "easy hack" pass)

- Date: 2026-12-18 (GMT+7)
- Trigger: the owner asked whether the site is still easy to attack. This pass
  closes the remaining items that would qualify as "easy" plus the leftover
  hardening backlog: **F-17 (new, public demo credentials)**, **F-15**, **N-02**,
  **N-03**, **N-05**, **N-06**.
- Environment: local repository, isolated test DB; live checks read-only against
  the local dev server. Full backend suite: **1249 passed · 0 failed** (104.7 s).

---

## 1. F-17 (new, High in a live deployment) — public demo password seeded on every boot

### What was found
`app/services/seed.py` runs on every startup with any environment except `test`
— **including production** — and creates `demo@desk.local` with the password
`demo1234` (printed in `README.md` and `DEPLOY.md`) on the top **premium**
(`vip`) plan. The boot log also printed the password. Anyone who read the repo
could log into the live site as the demo account, spend its (unlimited) LLM
quota and see/alter its data.

### What changed
- `app/core/config.py`: `seed_demo: bool | None = None` (auto) and
  `demo_password: str = ""` (`SPT_DEMO_PASSWORD`).
- `app/services/seed.py`:
  - `demo_seed_enabled()` — auto: on outside production, **off in production**;
    `SPT_SEED_DEMO=1/0` can force it.
  - `_demo_password()` — in production returns `None` unless
    `SPT_DEMO_PASSWORD` is set; the public default is never used in prod.
  - `lock_default_demo_login()` — when seeding is off, an existing
    `demo@desk.local` that still authenticates with `demo1234` has its password
    replaced with a disabled marker (login impossible) and a warning is logged;
    if `SPT_DEMO_PASSWORD` is set, the password is rotated to it instead.
  - `seed()` refuses to create the demo account in production without
    `SPT_DEMO_PASSWORD`; the printed boot line never shows a password in prod.
- `app/main.py` lifespan: seeds when enabled, otherwise calls
  `lock_default_demo_login()`.
- `tests/test_phase3_security.py`: 2 tests — auto-off in prod + override
  precedence; the public password is disabled on an existing demo account
  (login → 401) and only the operator password works afterwards.

### Deploy action
- On the live Render service: nothing to do to get the safe default (the next
  boot locks `demo@desk.local` if it still uses `demo1234`). If you want a demo
  login on the live site, set `SPT_DEMO_PASSWORD` to a private value.
- Optionally delete/disable the old demo rows in the Neon database if you no
  longer need them.

---

## 2. F-15 — Unpinned Python dependencies, no automated audit

- `backend/requirements.txt` now pins every direct dependency to the exact
  version the test suite ran against (`fastapi==0.165.2`, `uvicorn[standard]==0.55.0`,
  `sqlalchemy==2.1.10`, `psycopg[binary]==3.3.10`, `pydantic==2.14.4`,
  `pydantic-settings==2.16.4`, `email-validator==2.4.0`, `numpy==2.5.5`,
  `httpx==0.29.0`, `websockets==17.4`, `pysignalr==1.3.3`, `defusedxml==0.7.1`).
- `backend/requirements-dev.txt` adds `pip-audit>=2.10` and `bandit>=1.9`.
- `.github/workflows/ci.yml` gained a **Security** job:
  - `pip-audit -r requirements.txt` (with the four N-01 `orjson` advisories
    explicitly ignored and documented until a fix exists),
  - `bandit -r app -q -ll -s B324` (B324 = accepted cache-key sha1, N-04),
  - `npm audit --omit=dev --audit-level=high`.
- Local verification: `pip-audit ... ` → "No known vulnerabilities found, 4
  ignored"; `bandit` → exit 0, no findings at medium+; `npm audit --omit=dev` →
  **0 vulnerabilities**.

## 3. N-02 — `zod` high advisory (frontend)

`zod` was listed in `homepage/package.json` but **not imported anywhere in
`src/`** (the only hits were Next.js's own bundled dev-tools copy). Removed the
unused dependency (`npm uninstall zod`); `npm audit --omit=dev` reports **0
vulnerabilities** — no breaking upgrade needed. `tsc --noEmit` and the
production build stay clean.

## 4. N-03 — untrusted RSS/Atom XML

`app/services/news.py` now parses feeds with `defusedxml.ElementTree` and
catches `DefusedXmlException` alongside `ParseError`. Test: a "billion laughs"
document returns `[]`, a normal feed still parses.

## 5. N-05 — provider URL scheme

`urlopen` calls in `app/services/positioning.py` and `app/services/sentiment.py`
now refuse any URL whose scheme is not `https` (defence in depth; the URLs are
constants). Test: `file://`, `http://`, `ftp://` raise `ValueError`.

## 6. N-06 — anonymous SSE holder cap

`GET /api/v1/markets/stream` now tracks open streams per client (via
`client_ip`) and overall: max **4 per client**, **64 total**; beyond that the
endpoint answers `429 rate_limited`. Slots are released in the generator's
`finally`. Test covers reserve/release and both caps.

---

## 7. Test summary

| Run | Result |
|---|---|
| `tests/test_phase3_security.py` (new) | **5 passed** |
| Full backend suite `pytest -o addopts=""` | **1249 passed · 0 failed** (104.7 s) |
| `pip-audit -r requirements.txt` (with 4 documented N-01 ignores) | clean |
| `bandit -r app -ll -s B324` | exit 0 |
| `npm audit --omit=dev` | 0 vulnerabilities |
| `tsc --noEmit` / prod build | clean / success (zod removal does not touch code) |

## 8. Files changed

`backend/app/core/config.py`, `backend/app/services/seed.py`, `backend/app/main.py`,
`backend/app/services/news.py`, `backend/app/services/positioning.py`,
`backend/app/services/sentiment.py`, `backend/app/api/markets.py`,
`backend/requirements.txt`, `backend/requirements-dev.txt`,
`.github/workflows/ci.yml`, `homepage/package.json`, `homepage/package-lock.json`,
`backend/tests/test_phase3_security.py` (new), `SECURITY_REMEDIATION_PHASE_3.md`.

## 9. What is still not perfect (honest list)

1. **Production env actions only the owner can do:** set `SPT_TRUST_PROXY_HEADERS=1`,
   add `SPT_SMTP_*` for email verification, (optionally) `SPT_DEMO_PASSWORD`,
   then redeploy backend + frontend. Until then: rate limits share one bucket
   behind the proxy and new users cannot self-verify email.
2. **CSP `script-src` still allows `'unsafe-inline'`** (nonce-based CSP needs
   middleware in the Next app shell — next hardening pass).
3. **N-01** `orjson 3.13.0` (transitive via `pysignalr`, not called by Sabay
   code) — no fixed release exists yet; tracked in CI with explicit ignores.
4. **E-mail squatting at registration** remains (someone can register an
   address they don't own → owner gets "already registered"); they cannot take
   over or link Google to an unverified account, and staff can see it.
5. **No 2FA, no password-reset flow** — product features, not vulnerabilities.
6. **Legacy `email_verified=True`** on accounts created before Phase 2.
