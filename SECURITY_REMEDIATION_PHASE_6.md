# SABAY ANALYTICS — Remediation Phase 6: anti-automation / anti-spam

- Date: 2026-12-18 (GMT+7)
- Goal: make automated/AI-driven abuse of the login page and public auth forms
  expensive and mostly useless, without CAPTCHA keys or external services.
- Verification: backend suite **1299 passed · 0 failed**; `ruff check app` clean;
  `tsc --noEmit` clean; production Next build OK; live check of honeypot + demo
  sign-in (0 console errors).

---

## 1. Persistent progressive login lockout (new)

`app/services/login_throttle.py` + table `login_throttles` (PostgreSQL/SQLite).

- Two keys per attempt, stored **hashed** (`email:<sha256>`, `ip:<sha256>` — the
  table holds no raw addresses):
  - **e-mail key** follows the target account — rotating IPs does not reset it;
  - **IP key** follows the attacker address — rotating account names does not reset it.
- Counting window: 10 failures → **lock 5 min**; next 10 → 10 min; then 20 / 40 /
  80 min; capped at **2 h** (6 strikes). A quiet 30 min without a failure resets
  the counting streak.
- Rows are in the database, so unlike the in-memory minute buckets they survive
  a worker restart and are shared across workers.
- A successful sign-in clears the e-mail key (the IP key keeps its history so a
  valid account cannot be used to wipe an address's abuse record).
- Applied to: `POST /auth/login`, `POST /auth/2fa/verify`,
  `POST /auth/password/reset`.
- Responses: `429 rate_limited` with `{ "retry_in_ms": … }` **and** the standard
  `Retry-After` header (seconds, rounded up). The login/forgot UI now reads
  `retry_in_ms` and shows "Try again in 5 min".
- Works together with the existing per-minute buckets (20/min per IP, 10/min per
  e-mail) — the buckets stop bursts, the table stops the next window.

## 2. Spam caps on the public forms
- `POST /auth/register`: 10/min **and 20/hour** per IP (was 10/min only).
- `POST /auth/password/forgot`: 10/15 min **and 30/hour** per IP (was 10/15 min).
- Together with the existing per-e-mail caps (3/15 min for forgot) and the
  e-mail-verification gate, mass signup / reset-mail flooding is bounded.

## 3. Honeypot field (naive-bot filter)
- `LoginIn`, `RegisterIn`, `PasswordForgotIn`, `PasswordResetIn` accept an
  optional `website` field (default empty). A non-empty value is rejected with
  **400 `bad_request` "Request rejected."** before any rate-limit/hash/mail work.
- The login/signup/forgot form in `auth-form.tsx` renders an off-screen
  `input[name=website]` that real users never see or fill; `deskApi.login/
  register/forgotPassword/resetPassword` send it with the request. Legitimate
  API clients simply omit the field.

## 4. What this stops — and what it does not
Stops / limits:
- AI/human brute force on one account from a single IP or rotating IPs (e-mail
  key follows the target, lockout survives restarts for up to 2 hours).
- Password spraying / credential stuffing across accounts from one IP (IP key).
- Mass signup and reset-mail flooding (hourly IP caps + per-e-mail caps).
- Naive form-filling bots (honeypot).

Honest limits:
- A distributed botnet using many IPs × **different** e-mail targets is still
  bounded only per key (strong passwords + e-mail verification remain the real
  defence); no CAPTCHA or external WAF is configured.
- A shared NAT/corporate IP can be locked for 5 min after 10 failures across its
  users — intentional trade-off; real client IPs work via `SPT_TRUST_PROXY_HEADERS=1`.
- A determined bot can leave the honeypot field empty; the honeypot is a filter,
  not a boundary.
- The per-minute buckets remain process-local (single worker per `render.yaml`);
  the new lockout table is the persistent layer.

## 5. Tests
`backend/tests/test_login_lockout.py` — **6 tests**: 10 failures lock the account
across the minute window (429 + `retry_in_ms` + `Retry-After`, correct password
blocked until expiry, cleared on success), unknown e-mail gets the identical
lockout, escalation to the 2-hour cap (strike table), honeypot rejection on all
four forms, 20/hour signup cap, restart-safe rows with no raw IP stored.
`tests/test_redteam.py` throttle test now clears persistent throttle rows around
its run so it is isolated from other tests' `dev`/`prod` login attempts.

## 5b. Dormant Cloudflare Turnstile support (free bot check, off without keys)
- **Config:** `SPT_TURNSTILE_SITE_KEY` + `SPT_TURNSTILE_SECRET` (both must be set;
  empty by default). `GET /api/v1/auth/turnstile` returns
  `{configured, site_key}` — never the secret.
- **API:** when on, `POST /auth/login`, `/auth/register`, `/auth/password/forgot`
  and `/auth/password/reset` require a valid `turnstile_token` (400 "Human
  verification failed" when missing/invalid). `app/services/turnstile.py` posts to
  Cloudflare `siteverify` (8 s timeout). A Cloudflare **network failure fails
  open** (logged warning) so an outage cannot lock the desk out; an explicit
  `success: false` still blocks.
- **Frontend:** `components/auth/turnstile.tsx` loads the Turnstile script
  explicitly and renders the widget on the login/signup/forgot card only when
  `configured` is true; tokens are single-use and the widget resets after every
  failed submit. `proxy.ts` CSP now allows `https://challenges.cloudflare.com` for
  `script-src` and `frame-src`.
- **Verified end-to-end** with Cloudflare's documented test keys (always-pass
  sitekey/secret): widget rendered, demo sign-in succeeded, 0 console errors;
  then restored to dormant (no keys) and confirmed `/auth/turnstile` is
  `configured: false`.
- **Activation (owner):** create a free Turnstile widget with your domain +
  `localhost`, set both env vars on Render, redeploy backend; redeploy frontend
  once so the updated CSP is live. No Vercel env vars are needed.

## 6. Files
- `backend/app/services/login_throttle.py` (new)
- `backend/app/models.py` (`LoginThrottle`)
- `backend/app/api/auth.py` (checks, failure recording, clears, hourly caps, honeypot)
- `backend/app/core/errors.py` (`Retry-After` on 429)
- `backend/app/schemas.py` (`website` honeypot field)
- `homepage/src/lib/desk-api.ts`, `homepage/src/components/auth/auth-form.tsx`
  (honeypot input, retry countdown message)
- `backend/tests/test_login_lockout.py` (new), `backend/tests/test_turnstile.py` (new, 4 tests), `backend/tests/test_redteam.py` (isolation)
- `backend/app/services/turnstile.py`, `backend/app/core/config.py` (Turnstile keys),
  `backend/app/schemas.py` (`turnstile_token`), `homepage/src/components/auth/turnstile.tsx` (new),
  `homepage/src/proxy.ts` (CSP for challenges.cloudflare.com)

## 7. Environment note
The local dev backend reads `SPT_DATABASE_URL` from `backend/.env` and runs
against the remote PostgreSQL (Neon) database — `init_db()` created
`login_throttles` and confirmed the four Phase 5 columns there; the local SQLite
`backend/data/desk.db` is not the database the running server uses.
