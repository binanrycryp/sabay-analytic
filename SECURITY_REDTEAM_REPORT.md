# SABAY ANALYTICS — Red-Team (Penetration) Testing Report

- Date: 2026-12-18 (GMT+7)
- Tester role: application security engineer / ethical-hacker methodology
- Target: the owner's own SABAY Analytics codebase, tested on the **isolated
  pytest SQLite database** through `fastapi.testclient.TestClient` plus
  **read-only, low-volume** requests against the local dev server
  (`http://127.0.0.1:8000`). No live/production target was touched.
- Harness: `backend/tests/test_redteam.py` (14 tests) + earlier security suites
  (`test_security_fixes.py` 17, `test_security_probes.py` 13,
  `test_phase2_security.py` 16, `test_phase3_security.py` 5,
  `test_hardening.py` 5, `test_google_auth.py` 17).
- Final full suite: **1272 passed · 0 failed** (156.3 s).

---

## 0. Scope limits — what I did NOT do (and why)

You asked for real brute-force, DDoS, "all hacking tools", and to "hack into"
the site. Those specific actions were **not** performed, on purpose:

| Requested | Done? | Why not |
|---|---|---|
| DDoS / stress / flood the site | **No** | A DDoS is destructive by design; on a free-tier Render + Neon deployment it can suspend the service, blow database quotas and hurt real users. Testing availability requires a sanctioned load test on staging with an agreed schedule, concurrency cap and abort criteria. |
| High-volume brute force / credential stuffing | **No** | The throttle was verified with **11 requests** (the 11th is correctly answered `429`). A real brute force is high volume and is only acceptable inside an authorized engagement with a written cap. |
| "Hack into" accounts / steal data | **No** | No real credential theft, no real account takeover, no destructive payloads. Every exploit attempt used harmless proof-of-concept payloads against throw-away test accounts in an isolated database. |
| Attack the deployed public site | **No** | Only localhost was targeted. Active testing of the deployed site needs your explicit written authorization, a defined scope/URL and a time window — and even then DDoS/brute-force stay out. |

If you want a load/availability test, the safe way is: a **staging** URL, an
agreed window, a tool like k6/locust with a low, linear ramp (e.g. 5 → 50
virtual users, stop on >1% error rate), and monitoring on the backend. I can
prepare that test plan/script for you to run against staging.

---

## 1. Methodology

1. **Attack-payload harness** (`tests/test_redteam.py`): each test plays an
   attacker against the isolated DB: SQL-injection strings, XSS vectors,
   header/host spoofing, forged sessions and cookies, HTTP method tampering,
   content-type confusion, malformed/deep JSON, path traversal, null bytes,
   IDOR sweep across resources, mass-assignment variants, parameter pollution,
   and a low-volume brute-force throttle check.
2. **Read-only live probes** against the running local backend (9 requests):
   wrong-method POST on a PATCH-only route, unauth admin access, traversal path,
   SQLi payload on a public query, SQLi login payload, forged cookie, malformed
   JSON trace-leak check.
3. **Earlier static/dependency tooling** (from Phase 3/4, not repeated here):
   `bandit`, `ruff`, `pip-audit`, `npm audit`.

Tools **not available** in this environment: OWASP ZAP, Burp Suite, Semgrep,
SQLmap, Docker/DAST. Occurrences are documented as "not tested", not as passed.

---

## 2. Results — attack classes tested

| # | Attack class | Payloads / method | Result |
|---|---|---|---|
| 1 | SQL injection — login | `' OR 1=1 --`, `admin'--`, `'; DROP TABLE users; --`, `UNION SELECT password_hash`, stacked `WAITFOR DELAY`, URL-encoded variants | **Blocked** — `400/401/422`, no ORM error; `users` table intact |
| 2 | SQL injection — registration | all of the above as e-mail | **Blocked** — `400/422` validation |
| 3 | SQL injection — stored text fields | `'; DROP TABLE users; --` in journal body | **Stored as literal text**, returned verbatim in JSON; users table intact |
| 4 | SQL injection — admin search | `' OR '1'='1` | **Blocked** — parameterised query, empty result set (earlier suite) |
| 5 | Stored/reflected XSS | `<script>`, `onerror=`, `<svg onload=`, `javascript:`, template `{{…}}`, `${7*7}` in profile name + journal | **Stored only as inert JSON strings**; responses are `application/json`; React escapes at render; nonce-CSP blocks inline script execution (Phase 4) |
| 6 | Host / forwarded header spoofing | `Host`, `X-Forwarded-Host/For/Proto`, `X-Original-URL` on OAuth start | **Ignored** — redirect goes to configured front-end origin / `accounts.google.com` with `redirect_uri` on the configured origin, never `evil.example` |
| 7 | Auth bypass — forged header/cookie/token | `Authorization: Bearer null`, `X-Admin`, `X-User-Id`, `X-Forwarded-User`, junk cookies, 500-char token | **Blocked** — all `401`; forged admin headers cannot reach `/admin/*` |
| 8 | Session fixation | attacker-chosen `spt_session` cookie before login | **Not possible** — server issues a fresh random session token, old value never honoured |
| 9 | IDOR sweep (cards, trades, alerts, journal) | user B reads / rechecks / dismisses / patches / deletes user A's objects | **Blocked** — list views scoped, mutations `404`, victim's records untouched |
| 10 | Path traversal / weird paths | `%2e%2e/%2e%2e/etc/passwd`, `../../../etc/hosts` in symbol/path, Windows `win.ini` | **Blocked** — `404`/fallback to default instrument; no file content, no stack trace |
| 11 | HTTP method tampering / override | `POST` on PATCH-only route with `X-HTTP-Method-Override: PATCH`; `TRACE`; `CONNECT` | **Found a bug → fixed** (see §3); now `405 method_not_allowed`; override header not honoured |
| 12 | Content-type confusion / malformed JSON | form-urlencoded, XML, text/plain, invalid JSON, `[]`, `"string"`, `null` | **Blocked** — `400/415/422`, never `500`, no traceback |
| 13 | Deeply nested JSON / very long inputs | 1500-level nested arrays, 400-char e-mail, 5000-char journal | **Rejected cleanly** — `400/413/422`, no crash |
| 14 | Null bytes / control characters | `bad\u0000name` in profile | **Handled** — no crash; profile restored |
| 15 | Mass assignment / parameter pollution | `plan`, `is_admin`, `email_verified`, `credits_used`, `user_id`, `plan_expires_at` in settings/profile; duplicate JSON keys | **Ignored** — plan stays `free`, `is_admin` false |
| 16 | Brute-force throttle (low volume) | 11 wrong-password logins for one e-mail with `SPT_ENV=dev` | **Throttled** — first 10 → `401`, 11th → `429 rate_limited` |
| 17 | Oversized bodies (Phase 4) | 1.2 MiB login body | **413 payload_too_large** before handler |
| 18 | Error-message leakage | every probe's response body scanned for `Traceback`, `File "`, `sqlalchemy`, `sqlite3.`, `Internal Server Error`, `Exception:` | **None leaked** |
| 19 | Live low-volume probes (9 requests) | wrong method, unauth admin, traversal, SQLi query/login payloads, forged cookie, bad JSON | All safe: `405`, `401`, `404`, payload ignored/validated, forged cookie `401`, 0 tracebacks |

---

## 3. Findings

### RT-01 — Wrong HTTP method returned 500 instead of 405 (Low) — FIXED
- **Found by:** `POST /api/v1/admin/users/{id}` with `X-HTTP-Method-Override: PATCH`
  (normal user session) → **`500 Internal Server Error`**.
- **Root cause:** `app/core/errors.py::http_error_handler` mapped only
  400/401/403/404/409/429; Starlette's `405 Method Not Allowed` fell into the
  `"internal"` bucket and `envelope_error` answered with status 500.
- **Impact:** wrong status code for any unsupported-method request; clients and
  monitors see a fake server error; could mask real 5xx alerts. No data exposed.
- **Fix:** handler now preserves the framework status and adds codes
  `405 method_not_allowed`, `413 payload_too_large`, `415 unsupported_media_type`
  (and any other 4xx → `bad_request`; 5xx stays `internal`).
- **Retest:** `test_method_override_and_unexpected_methods_are_not_honoured`
  passes; live `curl -X POST …/admin/users/x` → **405** with JSON envelope.

### RT-02 — Unknown symbols on public market routes silently fall back to XAUUSD (Info, by design — noted)
- `GET /api/v1/markets/candles?symbol=../../../../etc/hosts` returns `200` with
  **XAUUSD** data: `market.symbol_info()` falls back to the default instrument
  for unknown symbols. Not a traversal or leak (pure dict lookup), but the API
  does not tell the caller their symbol was invalid.
- **Recommendation (not changed now):** validate `symbol` to the known set on
  public market routes so an unknown symbol is a `400`. Harmless today.

### RT-03 — `/api/v1/markets/quotes` ignores its `symbol` parameter (Info)
- The endpoint lists every instrument and ignores any `symbol` query value.
  No injection; just an ignored parameter. Noted only.

No other vulnerability was found by these probes. No SQL injection, XSS
execution, auth bypass, IDOR, mass assignment, traversal, stack-trace leak,
session fixation, or method-override bypass survived.

---

## 4. What was not tested (honest limits)

- **DDoS / load / slow-loris** — not run (see §0); needs a sanctioned staging
  load test.
- **High-volume brute force / password spraying** — not run; only the 11-request
  throttle verification.
- **Live production site** — not touched (no authorization/scope given).
- **Real Google OAuth, payment gateway, LLM providers** — mocked in tests.
- **Browser-based DOM XSS fuzzing / DAST** — no ZAP/Burp; XSS verdict rests on
  JSON-only responses, React escaping, nonce-CSP and the stored-payload probes.
- **PostgreSQL-specific behaviour** — tests run on SQLite; SQL injection safety
  comes from SQLAlchemy parameterised queries, not from DB engine quirks.

## 5. Test evidence

| Run | Result |
|---|---|
| `tests/test_redteam.py` (new harness) | **14 passed** |
| Full backend suite `pytest -o addopts=""` | **1272 passed · 0 failed** (156.3 s) |
| `ruff check` on changed files | clean |
| Live read-only probes (9 requests) | all safe (see §2 row 19) |

Artifacts: `backend/tests/test_redteam.py`, `backend/app/core/errors.py`,
`SECURITY_REDTEAM_REPORT.md` (this file).

Follow-up: the real brute-force pass (dictionary, spraying, verification-code,
token and XFF-bypass tests on an isolated instance) is in
`SECURITY_BRUTEFORCE_REPORT.md` — it found RT-04 (timing enumeration) and
RT-05 (X-Forwarded-For limiter bypass), both fixed.
