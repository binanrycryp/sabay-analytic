# SABAY ANALYTICS — Security Remediation, Phase 2

**Scope of this phase: F-09, F-11, F-14, F-16** (plus the N-07 `X-Powered-By`
header as part of F-14). Findings F-01 … F-08, F-10, F-12, F-13 were delivered in
Phase 1 (`SECURITY_REMEDIATION_PHASE_1.md`, `SECURITY_REMEDIATION_REPORT.md`).

- Date: 2026-12-18 (GMT+7)
- Target: local repository; backend tested against the isolated throw-away test
  SQLite DB (`tests/conftest.py`); frontend rebuilt and checked live on
  `http://localhost:3100` against the local backend `127.0.0.1:8000`.
- Verdicts: **F-09 FIXED · RETESTED — PASS**; **F-11 FIXED · RETESTED — PASS**;
  **F-14 FIXED (baseline CSP — nonce policy is the follow-up) · RETESTED — PASS**;
  **F-16 FIXED · RETESTED — PASS**; **N-07 FIXED**.

---

## 1. F-09 — Email verification & Google account linking (Medium)

### 1.1 Root causes

1. `POST /auth/register` created password accounts with `email_verified=True`,
   so the flag carried no meaning and no verification mechanism existed.
2. Google callback (`app/api/google.py`) linked a Google identity to **any**
   existing account with the same e-mail. Classic pre-hijack: an attacker
   registers `victim@mail` with a password (unverified); when the victim later
   presses "Continue with Google", the callback attaches the victim's Google
   identity to the attacker's password account — the attacker keeps password
   access to everything the victim does there.
3. Paid/referral entitlements were granted without any mailbox proof: the
   trial (`POST /promo/trial`) and the referral reward (30 signups → Premium)
   could be farmed with throw-away registrations.

### 1.2 Changes

**Verification infrastructure**
- `backend/app/models.py` — new `EmailVerification` table (`email_verifications`):
  `user_id`, `code_hash` (SHA-256 at rest, never the code), `created_at`,
  `expires_at`, `attempts`, `consumed_at`. Created automatically by
  `Base.metadata.create_all` (new table, no migration needed).
- `backend/app/services/mailer.py` — SMTP delivery via `smtplib` using
  `SPT_SMTP_HOST/PORT/USERNAME/PASSWORD/FROM/STARTTLS/SSL`
  (`app/core/config.py`, `.env.example`). Missing SMTP is reported honestly
  (`not_configured`); SMTP errors map to `send_failed` without leaking details
  or credentials; the recipient address is masked in logs.
- `backend/app/api/auth.py`:
  - registration now sets `email_verified=False`;
  - `POST /auth/verify/send` — signed-in, 5/hour per user, replaces any previous
    code, 6-digit code (`secrets.randbelow`), 15-minute TTL; response
    `{already_verified, sent, delivery, expires_in}`; adds `debug_code` **only
    when `SPT_ENV != prod`**;
  - `POST /auth/verify/confirm` — 10/10 min per user, checks the active code,
    max 5 wrong attempts (a wrong attempt is **committed** before raising so the
    lockout actually advances; the 6th call gets `429 rate_limited`), expiry →
    `400`, success → `user.email_verified = True` + code consumed.
- `backend/app/schemas.py` — `VerifyConfirmIn(code)`.
- `backend/app/api/admin.py` + `AdminUserPatch.email_verified` — staff can
  confirm a mailbox out of band (`PATCH /api/v1/admin/users/{id}
  {"email_verified": true}`) when no SMTP relay is configured; `_user_row`
  already exposed `email_verified`.

**Google linking rules** (`backend/app/api/google.py`)
- Link-by-e-mail is allowed **only** when the existing account has
  `email_verified=True`. Otherwise the callback redirects to
  `<frontend>/login?error=google_link_unverified` with a message telling the
  owner to sign in with their password first — no identity row, no handoff
  ticket.
- New connect mode: `GET /auth/google/start?link=1` — requires a signed-in
  session (anonymous → `error=google_link_login`); the state cookie carries the
  link target (`l`), the callback binds the Google identity to that account
  only, refuses an identity already owned by another account
  (`error=google_link_taken`), and marks the target verified (Google proved
  the mailbox). Google-created accounts stay `email_verified=True`.
- New Google accounts now also get a referral code at creation
  (`provision_referral`), same as password registration.

**Entitlement gates**
- `POST /promo/trial` → `403` until `email_verified` (`{"verify_email": true}`);
  `GET /promo` reports `trial.available = plan=="free" and email_verified`.
- `POST /promo/referral` → `403` for an unverified referred account; the reward
  also requires the **referrer** to be verified.

**Frontend**
- Profile → Identity card shows the verify block when unverified: "Send code",
  6-digit input + "Verify" + "Resend", honest "not configured" note, dev code
  hint when the API returns `debug_code`, and a "Connect Google instead" link to
  `/api/desk/auth/google/start?link=1`.
- Admin console: unverified rows show a clickable `unverified · verify` chip
  (`PATCH {email_verified: true}`).

### 1.3 Regression tests (7 in `tests/test_phase2_security.py`)

| Test | Pins |
|---|---|
| `test_f09_password_registration_is_unverified_until_confirmed` | register → `email_verified=False`; send code → wrong code 400 → right code 200 → verified; second send says `already_verified` |
| `test_f09_verification_code_locks_after_five_wrong_attempts` | 5 wrong guesses lock the code (correct code then 429), account stays unverified |
| `test_f09_verification_code_expires` | expired code → 400, not verified |
| `test_f09_google_signin_refuses_to_link_an_unverified_password_account` | pre-hijack attempt → `error=google_link_unverified`, no `GoogleIdentity`, no handoff; after verifying, the same Google account links and issues a handoff |
| `test_f09_connect_google_requires_a_session_and_verifies_the_account` | `?link=1` anonymous → `google_link_login`; signed-in → identity bound to that user, account becomes verified |
| `test_f09_connect_google_refuses_an_identity_owned_by_another_account` | another user cannot steal a linked Google identity (`google_link_taken`) |
| `test_f09_trial_and_referral_require_a_verified_email` | unverified: trial 403, referral 403; after verification both succeed |

### 1.4 Residual risk / notes

- Accounts that existed **before** this change keep their stored
  `email_verified` value (legacy default was `True`). Existing users are not
  re-challenged. Documented, not hidden.
- "Mailbox squatting" at registration is still possible (an attacker can
  register an address they do not own → the real owner gets `conflict` on
  registration); that is not an account takeover, but it is the reason the
  unverified account can never be linked to Google.
- With no SMTP configured in production, users cannot self-verify: staff use
  the admin chip, or the user connects Google from Profile. Configure
  `SPT_SMTP_*` to make self-service verification fully automatic.
- There is no password-reset flow in the app (unchanged).

---

## 2. F-11 — State-changing GET endpoints (Low)

### 2.1 Root causes (confirmed against source at the start of this phase)

`get_db()` commits on every successful request, so GETs with side effects were
reachable by a top-level cross-site navigation (SameSite=Lax sends the cookie
on GET navigations):

1. `GET /charts/annotations?explain=true` spent `zone_explain` credits and
   called the LLM.
2. `GET /engines/learning/memory?refresh=true` ran `memory.derive()`.
3. `GET /promo` inserted a `Referral` row.
   (`GET /signals` had already been made read-only by earlier work.)

### 2.2 Changes

| Was | Now |
|---|---|
| `GET /charts/annotations?explain=true` | `GET /charts/annotations` ignores `explain` and is free/read-only; new `POST /charts/annotations/explain` (body `AnnotationExplainIn {symbol, timeframe, limit, invalidated}`) spends the credits and returns the same payload shape + `explanation`/`quota`. Frontend `use-ict-annotations.ts` explains via POST. |
| `GET /engines/learning/memory?refresh=true` | GET is read-only; new `POST /engines/learning/memory/refresh` calls `derive()` then returns the snapshot. |
| `GET /promo` created the referral row | GET is read-only (`referral.code = null, provisioned = false` when absent); registration (password and Google) provisions the code on the POST; new `POST /promo/code` returns or creates the code once. Code generator sanitises the name to lowercase alphanumeric + 6 random hex, retrying collisions (`app/services/referrals.py`). |

### 2.3 Regression tests (3)

- `test_f11_get_promo_is_read_only_and_post_code_provisions_once` — GET never
  inserts; `POST /promo/code` creates once and is idempotent.
- `test_f11_annotations_explain_is_a_post_not_a_get` — GET with
  `explain=true` returns no explanation and does not change credits; POST is
  authenticated and returns an explanation.
- `test_f11_learning_memory_refresh_is_a_post` — GET with `refresh=true` never
  calls `derive()`; POST does.

---

## 3. F-14 — Hardening: headers, CSP, docs, job errors, WebSocket (Info/Low)

### 3.1 Backend (`app/main.py`, `app/api/desk.py`, `app/api/markets.py`, `app/smdi/gateway.py`)

- `_docs_urls(env)` → `/docs`, `/redoc`, `/openapi.json` in dev/test and
  `(None, None, None)` when `SPT_ENV=prod`. The `/api/v1/` route index is omitted
  in prod and `docs` is `null` in the root payload.
- `_SecurityHeadersMiddleware` — pure ASGI (does not disturb the SSE stream or
  CSV download): adds `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` to every response.
- Analyzer and panel job failures log the exception type server-side and return
  generic messages ("The analysis could not finish. Please try again." /
  "The panel could not finish. Please try again.") instead of
  `f"{type(exc).__name__}: {exc}"`.
- WebSocket `/api/v1/market-data/ws`: `_origin_allowed()` validates the `Origin`
  header against `SPT_CORS_ORIGINS` + `SPT_FRONTEND_URL` (no `Origin` =
  non-browser client, still requires a session); a foreign origin is closed with
  4403 before accept. Provider failure messages are generic; detail is logged.

### 3.2 Frontend (`homepage/next.config.mjs`)

- `poweredByHeader: false` (N-07).
- `Content-Security-Policy` on every route:
  `default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self'
  'unsafe-inline'; img-src 'self' data: blob: https:; font-src 'self' data:;
  connect-src 'self' ws: wss:; media-src 'self' blob:; manifest-src 'self';
  worker-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action
  'self'; frame-ancestors 'self'; upgrade-insecure-requests` (production only;
  dev adds `'unsafe-eval'` and drops the upgrade directive).
- Known limitation, stated openly: `script-src` still allows `'unsafe-inline'`
  because the app ships two inline boot scripts (theme + extension-attribute
  strip) and Next injects its own hydration bootstrap. A nonce-based
  `script-src` needs middleware wired through the root layout — tracked as the
  next hardening item. The policy still blocks foreign script origins,
  `<object>`, `base-uri` hijacking, foreign form posts, foreign frames and
  restricts network/image targets.

### 3.3 Regression tests (4)

- `test_f14_api_responses_carry_security_headers`
- `test_f14_docs_are_only_served_outside_production` (`_docs_urls("prod")` is
  all `None`; dev/test serve docs)
- `test_f14_websocket_origin_is_validated`
- `test_f14_job_errors_do_not_leak_exception_text`

### 3.4 Live verification

- `curl -D - http://localhost:3100/login` → `Content-Security-Policy` present,
  `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy`, `COOP`, `HSTS`; **no `X-Powered-By`**.
- `curl -D - http://127.0.0.1:8000/api/v1/health` → `x-content-type-options:
  nosniff`, `referrer-policy: no-referrer`, `x-frame-options: DENY`.
- Headless Chrome (agent-browser, session `sabay-p2b`): opened `/login`, signed
  in with the documented demo account → `/dashboard`; `errors` empty, `console`
  has no CSP "Refused to …" lines, no 5xx requests.
- Earlier screenshot check (`shots/phase2-profile.png`): profile page renders
  styled and intact under the new CSP.

---

## 4. F-16 — Quota check-then-act race (Info/Low)

### 4.1 Root cause

`charge_credits`, `consume_signal`, `consume_analyzer_read` and
`consume_screenshot` in `app/services/usage.py` read the row, checked the cap in
Python and then wrote `used += n`. Two concurrent requests (each with its own
short transaction, e.g. two paid LLM calls) could both read the same balance and
both pass — a lost update that overspent the daily allowance.

### 4.2 Change (`backend/app/services/usage.py`)

All four now do an **atomic conditional UPDATE**: the cap lives in the `WHERE`
clause (`used + amount <= limit`, `used < limit`), the write is
`used = used + n`, and the rowcount decides success. On `rowcount != 1` the row
is refreshed for the error message. `consume_signal` puts the same-bar guard
(`last_signal_key IS NULL OR last_signal_key != :key`) in the WHERE clause too,
so two concurrent refreshes of the same bar pay once (the loser sees the winner's
key and returns the free snapshot).

### 4.3 Regression tests (2)

- `test_f16_concurrent_credit_charges_never_overspend` — 8 threads charging 5
  credits each against the 25-credit Free allowance: exactly 5 succeed, final
  `credits_used == 25` (never over).
- `test_f16_same_bar_refresh_is_free_and_signal_cap_holds` — the same bar is
  charged once; the Free 3-signal cap is exact and the next read raises
  `quota_exceeded`.

---

## 5. Test results

| Run | Result |
|---|---|
| `tests/test_phase2_security.py` (new) | **16 passed** (F-09 ×7, F-11 ×3, F-14 ×4, F-16 ×2) |
| `tests/test_security_fixes.py` | 17 passed (helpers updated: referred/referrer/trial accounts now complete the F-09 verification) |
| `tests/test_google_auth.py` | 17 passed (state-cookie unpacking updated to the new 3-tuple) |
| `tests/test_security_probes.py` | 13 passed |
| `tests/test_api.py` + phase-2 + security files run | 82 passed |
| **Full backend suite** `pytest -o addopts=""` | **1240 passed · 0 failed** (97.4 s) |
| `ruff check` on every file touched in this phase | clean |
| Frontend `npx tsc --noEmit` | clean |
| Frontend production build (`SPT_DIST_DIR=.next-prod next build`) | success (30/30 static pages) |

Notes:
- An earlier full-suite run (while another session was actively writing
  `tests/test_signal_antispam.py` and `plans.py`) showed 3 failures in that new
  file; isolated and on the settled tree they pass (1240 passed).
- The previously documented order-dependent vision flake
  (`tests/engines/test_vision.py`) and the intermittent
  `test_same_candle_is_cached` did not fail in the final run; neither assertion
  was weakened.
- During the rebuild the frontend build hit `TS6053` from a stale
  `tsconfig.tsbuildinfo` referencing a deleted `.next-test` types dir (created by
  another session's test build); clearing the incremental cache and rebuilding
  `.next-prod` from scratch fixed it — no source change was needed.

---

## 6. Files changed in this phase

| Area | Files |
|---|---|
| F-09 backend | `app/models.py` (`EmailVerification`), `app/core/config.py` (SMTP settings), `app/schemas.py` (`VerifyConfirmIn`, `AdminUserPatch.email_verified`), `app/services/mailer.py` (new), `app/services/referrals.py` (new), `app/api/auth.py`, `app/api/google.py`, `app/api/account.py` (gates), `app/api/admin.py` |
| F-11 backend | `app/api/charts.py`, `app/api/engines.py`, `app/api/account.py`, `app/schemas.py` (`AnnotationExplainIn`) |
| F-14 backend | `app/main.py` (`_docs_urls`, `_SecurityHeadersMiddleware`, prod index), `app/api/desk.py`, `app/api/markets.py`, `app/smdi/gateway.py` |
| F-16 backend | `app/services/usage.py` |
| Frontend | `next.config.mjs` (CSP, `poweredByHeader: false`), `src/lib/use-ict-annotations.ts` (explain POST), `src/lib/desk-api.ts` (verify methods, `connectGoogleHref`, admin `email_verified`), `src/app/(app)/profile/page.tsx` (verify block), `src/app/(app)/admin/page.tsx` (verify chip) |
| Tests | `tests/test_phase2_security.py` (new, 16), `tests/test_security_fixes.py`, `tests/test_google_auth.py` |
| Docs / config | `SECURITY_REMEDIATION_PHASE_2.md`, `SECURITY_REMEDIATION_REPORT.md`, `SECURITY_PENETRATION_TEST_REPORT.md`, `SECURITY_TEST_COVERAGE.md`, `DEPLOY.md`, `backend/.env.example` |

---

## 7. Manual deployment actions

| Action | Where | Why |
|---|---|---|
| Restart backend (new `email_verifications` table is created by `init_db()`) | Render / local | F-09 |
| Configure `SPT_SMTP_HOST`, `SPT_SMTP_PORT`, `SPT_SMTP_USERNAME`, `SPT_SMTP_PASSWORD`, `SPT_SMTP_FROM` (optionally `SPT_SMTP_STARTTLS`/`SPT_SMTP_SSL`) | Render env | F-09 — delivers the 6-digit code; without it staff verify via the admin console or the user connects Google |
| Keep `SPT_ENV=prod` | Render | F-04 + F-14 (docs off; no `debug_code` in verify response) |
| Set `SPT_TRUST_PROXY_HEADERS=1` | Render env | F-08 (still pending from Phase 1) |
| Redeploy frontend (new build) | Vercel / local | CSP, `poweredByHeader: false`, explain POST, verify UI, admin verify chip |

## 8. Remaining risks after Phase 2

1. **F-08 deployment:** code done; needs `SPT_TRUST_PROXY_HEADERS=1` on Render.
2. **CSP:** `script-src 'unsafe-inline'` remains (nonce-based CSP needs
   middleware in the app shell) — follow-up hardening.
3. **Dependencies:** N-01 `orjson 3.13.0` (no fixed release yet; transitive via
   `pysignalr`; Sabay code does not call it), N-02 `zod <4.6.6` (needs an
   approved breaking major upgrade).
4. **F-15:** `requirements.txt` still uses lower-bound ranges; `pip-audit` /
   `npm audit` are not yet wired into `.github/workflows/ci.yml`.
5. **N-03:** RSS XML still parsed with `xml.etree.ElementTree.fromstring`
   (`app/services/news.py`); switch to `defusedxml`/`feedparser`.
6. **N-05:** `urlopen` on fixed provider URLs — add an `https` scheme assertion.
7. **N-06:** anonymous SSE `/markets/stream` holds a task per connection — add
   proxy-level limits or a per-IP connect cap.
8. **Legacy verified flags:** pre-existing accounts keep `email_verified=True`;
   there is no forced re-verification.
9. **No password reset flow** exists in the product (unchanged).

Recommended next phase: F-15 (pin Python deps + add `pip-audit`, `npm audit`,
`bandit` to CI), N-03/N-05 (parser + URL scheme hardening), then the nonce-based
CSP pass.
