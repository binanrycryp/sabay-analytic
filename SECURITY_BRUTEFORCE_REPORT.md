# SABAY ANALYTICS — Brute-Force Testing Report (real, local isolated instance)

- Date: 2026-12-18 (GMT+7)
- Target: the owner's own SABAY Analytics **isolated instance** — separate
  throw-away SQLite database, `127.0.0.1:8011`, `SPT_ENV=dev` so the **real**
  rate limiter is active (it is skipped only when `SPT_ENV=test`).
- Harness: `ops/redteam_brute.py` (real HTTP requests, stdlib only). It seeds 27
  throw-away accounts, fires real login / verification-code / token guesses,
  waits for the 60 s limiter windows between phases, then deletes the database.
- Final state: **1273 backend tests passed · 0 failed** (158.8 s).

## What was and was not done

Done: real dictionary attacks (common-password list), password spraying across
24 accounts, verification-code guessing, 256-bit session-token guessing,
`X-Forwarded-For` rotation to try to bypass the limiter, and a login timing probe.

Not done, on purpose: nothing touched the real dev database, the live public
site, or any third party; no DDoS / availability flood (that is destructive and
needs a scheduled staging load test). Every account here was a throw-away user
in a temp SQLite file.

## Measured results

All phases run after **fixes** (final run). The pre-fix run that found RT-04 and
RT-05 is shown in §Findings.

| Phase | Real requests | Result |
|---|---|---|
| Login timing (existing e-mail vs unknown) | 12 failed logins | existing median **137.4 ms** vs unknown **128.7 ms** → **×1.1**, no usable timing leak (before the fix: 132.9 ms vs 8.4 ms → **×15.8**) |
| Verification-code brute force | 8 wrong codes for one account | `400 × 5`, then **`429` × 3** — the 5-attempt code lock holds; a 6-digit code with 5 tries and 15-min TTL is not brute-forceable |
| Dictionary attack — **legacy weak password** (`letmein1`, 8 chars, pre-policy) | common-password list, stop at hit/lock | **GUESSED ON ATTEMPT 6** — before the per-e-mail limit (10/min) stopped the attack → finding RT-06 |
| Dictionary attack — strong password (`Tr0ub4dor&3xK9-legacy`) | 12 common guesses | **10 × `401`, then `429` × 2** — per-e-mail limiter (10/min) stops the attempt at guess 11 |
| Password spraying (1 guess × 24 accounts) | 24 requests | **20 × `401`, then `429` at attempt 21** — per-IP limiter caps the whole attack at 20/min |
| `X-Forwarded-For` rotation (fake IP per request) | 22 requests from 22 fake IPs | **`429` at attempt 21** — spoofed headers no longer create fresh buckets (before the fix: 22 × `401`, **no 429 at all** — bypass, see RT-05) |
| Session-token guessing (`/me` with random Bearer + cookie) | 100 random 256-bit tokens | **0 valid sessions** (all `401`) |
| Limiter window reset | correct login 61 s after the last window | **`200`** — window recovers, no permanent lockout from an attack |

## Findings

### RT-04 — Login timing revealed whether an e-mail exists (Medium) — FIXED
- **Measured:** wrong password on a real account took **132.9 ms** (median of
  6); an unknown e-mail took **8.4 ms** → **×15.8** difference. Root cause:
  `verify_password()` (scrypt, ~130 ms) only runs when the user row exists.
  An attacker can enumerate valid accounts without a single guess.
- **Fix:** `app/api/auth.py` now verifies a well-formed dummy hash
  (`_DUMMY_HASH`) when the e-mail is unknown, so both paths cost one scrypt.
- **Retest:** **137.4 ms vs 128.7 ms (×1.1)** — timing leak gone. New test:
  `tests/test_hardening.py::test_unknown_email_login_still_runs_one_password_hash`.

### RT-05 — `X-Forwarded-For` rotation bypassed the per-IP rate limiter (High) — FIXED
- **Measured:** 22 login attempts with a different fake `X-Forwarded-For` each
  time → **22 × `401`, zero `429`**. The per-IP limiter never fired although
  22 requests hit one account pool in one window.
- **Root cause:** uvicorn's default `--proxy-headers` (with default
  `forwarded-allow-ips=127.0.0.1`) rewrote `request.client.host` from the
  caller-supplied `X-Forwarded-For` because the harness connects from
  127.0.0.1. `client_ip()` then saw 22 different "clients", each with a fresh
  bucket — independently of `SPT_TRUST_PROXY_HEADERS=0`. This would also apply
  in production whenever uvicorn considers the upstream peer trusted.
- **Fix:** launch uvicorn with **`--no-proxy-headers`** so uvicorn never edits
  `request.client`; client-IP trust is decided only by `SPT_TRUST_PROXY_HEADERS`
  + `client_ip()` (last XFF entry, F-08). Applied to `ops/watchdog-backend.ps1`,
  `ops/start-all.ps1` and `render.yaml` (`startCommand`), and documented in
  `DEPLOY.md`.
- **Retest:** same 22 rotated requests → **`429` first at attempt 21**; bypass closed.
- **Go-live check:** once on Render, confirm the edge overwrites/appends the
  real client address as the **last** XFF entry (that is the value
  `client_ip()` uses).
- **Operational note:** `ops/watchdog-backend.ps1` treats any `uvicorn app.main:app`
  process younger than 240 s as "backend starting", so a second local instance
  (like the brute-force harness) makes the watchdog skip starting :8000. Keep
  the harness on its own port and stop it when done.

### RT-06 — Weak legacy passwords fall inside the lockout allowance (Medium) — FIXED in Phase 5
- **Measured:** a pre-policy 8-char password (`letmein1`) sits at guess 6 of a
  normal top-10 common-password list → the attacker is **logged in on attempt 6**
  before the 10/min per-e-mail limit is reached. Strong passwords are safe
  (10 × `401` then `429`).
- **Scope:** new accounts are forced to ≥10 chars with letters + digits (F-19),
  so this affects **existing accounts created before the policy** (and any
  password that is simply common but meets the length rule).
- **Fixed (Phase 5):** `users.password_weak` is flagged at login, Settings shows a "change this password" prompt, and password change / reset clears it (see `SECURITY_REMEDIATION_PHASE_5.md`).
- **Further hardening (open, optional):**
  1. On successful login, if the stored password does not meet the current
     policy, show a "strengthen your password" prompt (or require a reset).
  2. Optionally reject the most common passwords on login by forcing a change.
  3. Add a visible security notice/e-mail after repeated failed logins.

### Observations (by design / accepted)
- The limiter is a **process-local fixed 60 s window** (single worker per
  `render.yaml`): it resets on restart and a burst can straddle a window edge.
  With per-e-mail 10/min an attacker could still try ~14k guesses/day/email
  slowly — strong passwords make that infeasible; there is no CAPTCHA or
  progressive account lock. Worth adding only if you want stricter posture.
- The `_bucket` dict keeps a key per attempted e-mail; entries are never pruned.
  An attacker limited to 20 req/min/IP adds ~20 keys/min, so growth is slow but
  unbounded over time. Low-risk hardening: prune expired entries occasionally.
- Registration still answers `409` for an existing e-mail (account enumeration
  by design of the signup form); standard trade-off, noted only.
- `GET /me` has no rate limit — harmless for 256-bit random tokens (0/100), and
  normal requests cost DB lookups only.

## Evidence
- Harness: `ops/redteam_brute.py` (re-runnable; deletes its temp DB)
- Logs: two full runs — pre-fix (found RT-04 + RT-05) and post-fix (all green)
- Full backend suite: **1273 passed · 0 failed** (includes the new dummy-hash test)
- Changed in this pass: `backend/app/api/auth.py`, `backend/tests/test_hardening.py`,
  `ops/watchdog-backend.ps1`, `ops/start-all.ps1`, `render.yaml`, `DEPLOY.md`
