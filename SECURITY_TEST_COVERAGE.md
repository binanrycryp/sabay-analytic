# SABAY ANALYTICS — Security Test Coverage

- Date: 2026-12-18 (GMT+7) — updated after Phase 2 (F-09, F-11, F-14, F-16, N-07)
- Environment: isolated pytest SQLite database (`tests/conftest.py`), `fastapi.testclient.TestClient`, mocked Google/LLM providers; live checks read-only against `127.0.0.1:8000` and `localhost:3100`.
- This file answers: **what was tested, what passed, what failed, what was not tested and why.**

## 1. Summary

| Metric | Result |
|---|---|
| Backend test suite (full) | **1299 passed · 0 failed · 1 warning** (Starlette httpx deprecation), 156.3 s (after the red-team pass) |
| Red-team probes (`tests/test_redteam.py`) | 14 passed (SQLi, XSS, host/header spoofing, forged sessions/fixation, IDOR sweep, traversal, method/content-type abuse, mass assignment, low-volume throttle, null bytes) |
| Phase-4 hardening tests (`tests/test_hardening.py`) | 5 passed (password policy, login/admin audit trail, audit access control, body-size limit, extra headers) |
| Phase-3 security tests (`tests/test_phase3_security.py`) | 5 passed (F-17 ×2, N-03, N-05, N-06) |
| Phase-2 security tests (`tests/test_phase2_security.py`) | 16 passed (F-09 ×7, F-11 ×3, F-14 ×4, F-16 ×2) |
| Security regression tests (`tests/test_security_fixes.py`) | 17 passed |
| Dynamic security probes (`tests/test_security_probes.py`) | 13 passed |
| OAuth tests (`tests/test_google_auth.py`) | 17 passed |
| Lint (`ruff check`) on changed files | clean |
| Static analysis (`bandit 1.9.4`, 46 677 LOC) | 5 High (all accepted B324 sha1 cache keys), 3 Medium (1 B314 RSS XML, 2 B310 fixed-URL urlopen), 30 Low (B101/B112) |
| Dependency audit — Python (`pip-audit`) | clean with 4 documented `orjson` ignores (N-01, no fixed release; unused by Sabay code); CI job added |
| Dependency audit — JS (`npm audit --omit=dev`) | **0 vulnerabilities** after removing unused `zod` (Phase 3) |
| Static analysis CI gate | `bandit -r app -q -ll -s B324` exits 0; added to `.github/workflows/ci.yml` (F-15) |

## 2. Category coverage matrix

| Category | Tested? | How | Result | Gaps / limitation |
|---|---|---|---|---|
| **SQL injection** | Partially | Login payloads (`' OR 1=1 --`), admin user search tautology, source review of every ORM query and `text(...)` use | **Pass** — parameterised ORM throughout; only dynamic SQL is the static `_ADDED_COLUMNS` migration DDL | No automated SQLmap run; no blind/time-based payloads sent |
| **NoSQL injection** | N/A | Stack uses SQL only (SQLite/PostgreSQL) | N/A | — |
| **Command / OS argument injection** | Source review | No `subprocess`, `os.system`, `eval`, `exec`, `pickle` in `backend/app` (grep) | **Pass** | No runtime probe |
| **SSTI / template injection** | Source review | API returns JSON only; frontend is React (no server-side template evaluation of user text) | **Pass** | — |
| **HTTP header / parameter pollution** | Partially | Source review: redirect targets never built from headers (F-01 fix); FastAPI typed params | **Pass** | Not fuzzed |
| **XSS (reflected / stored / DOM)** | Partially | Probe `test_xss_payload_is_stored_as_inert_json_data`; grep of `dangerouslySetInnerHTML` (only static theme scripts in `layout.tsx`); JSON-only API responses | **Pass** | **No browser DOM XSS run** (no Playwright/ZAP); relying on React escaping + JSON content type |
| **HTML injection / Markdown** | Source review | No `innerHTML` on user content; markdown renderer output escaped by React unless a raw-HTML path exists (none found) | Pass (source) | No runtime render test |
| **Authentication bypass** | Yes | Unauthenticated access to 11 protected routes → 401; forged state, expired/burned ticket, logout token replay | **Pass** | — |
| **Password policy (F-19)** | Yes (Phase 4) | Registration rejects <10 chars, digits-only, letters-only and common passwords; sign-in accepts legacy passwords | **Pass** | No breach-list lookup (offline small common list) |
| **Audit trail (F-18)** | Yes (Phase 4) | register/login/login_failed/admin patch recorded; `/admin/audit` 401 anon / 403 user / 200 staff | **Pass** | No UI page for the log yet (API only) |
| **Oversized payloads (F-20)** | Yes (Phase 4) | 1.2 MiB login body → 413; 1.2 MiB upload path reaches auth (allowed under the 12 MiB upload cap) | **Pass** | Tested via TestClient, not against a live slow-loris client |
| **Password storage** | Yes | `test_passwords_are_never_stored_in_plaintext`; source: scrypt hashes | **Pass** | — |
| **Brute force / throttling** | Partially | Source: per-address + per-email login throttle, register, Google start/exchange limits | Pass (source/unit) | Limiter is bypassed in `SPT_ENV=test`; no live lockout run against dev server |
| **Session fixation / fixation by cookie** | Yes | Session cookie is server-issued; logout invalidates; replay of old token → 401 | **Pass** | — |
| **Session cookie flags** | Yes | `test_session_cookie_is_httponly_and_samesite_lax`; `SPT_COOKIE_SECURE=1` in `render.yaml` | **Pass** | Secure flag not asserted in test env (false there by config) |
| **Session expiration** | Source review | `AuthSession.expires_at` checked in `CurrentUser` | Pass (source) | No time-travel test |
| **OAuth state / redirect (F-01)** | Yes | 17 tests in `test_google_auth.py`: forged state, evil Origin/Referer, forged legacy cookie, round trip, burned/expired ticket, `safe_next` | **Pass** | Real Google flow mocked |
| **OAuth CSRF** | Yes | State cookie HMAC + comparison test; connect-Google (`?link=1`) embeds the signed-in target in the state cookie | **Pass** | — |
| **Account linking (F-09)** | Yes (Phase 2) | 4 tests: unverified password account refuses Google link (pre-hijack), links after verification; connect-Google needs a session and binds to that user; another account's identity refused | **Pass** | Legacy accounts keep their stored verified flag |
| **Email verification (F-09)** | Yes (Phase 2) | 3 tests: register unverified → send code → confirm; 5-wrong-attempt lockout; expiry; `email_verified` flips; non-prod only `debug_code` | **Pass** | Real SMTP delivery not tested (no mail server); admin toggle covered by API field |
| **Privilege escalation (vertical)** | Yes | 5 admin endpoints + learning write with normal user → 403; mass assignment probe on profile | **Pass** | — |
| **IDOR / BOLA** | Yes | Trades list/patch/delete, journal, alerts across two accounts; job polling ownership (analyzer + panel) | **Pass** | Did not probe every resource id (cards, chat threads, strategies are read-only/public or owner-checked by source review) |
| **BFLA** | Yes | Admin routes and learning write routes with a normal user | **Pass** | — |
| **CSRF / state-changing GETs** | Yes (Phase 2) | All state-changing routes are POST/PATCH/DELETE; the three side-effecting GETs found in Phase 1 (explain, memory refresh, promo row) moved behind POST (3 tests); cookie `SameSite=Lax`; JSON body; CORS allow-list (probe) | **Pass** | Not exercised in a real cross-site browser scenario |
| **SSRF** | Source review | No endpoint accepts a user-controlled URL; provider URLs are constants; bandit B310 flagged two fixed-URL `urlopen`s | Pass (source) | No DNS-rebinding / redirect SSRF harness |
| **API: missing auth** | Yes | 11 protected endpoints → 401 | **Pass** | — |
| **API: rate limit bypass** | Source/unit | `client_ip()` unit test; anon buckets (F-07); limiter code review | Pass (code) | Limiter disabled in test env → no dynamic rate-limit exhaustion run |
| **API: mass assignment** | Yes | `PATCH /api/v1/profile` with `plan`, `is_admin`, `email_verified`, `plan_expires_at` | **Pass** — ignored by `ProfilePatch` |
| **API: input validation** | Source + existing tests | Pydantic limits (e.g. `image_base64` ≤ 9 MB, `image_mime` Literal png/jpeg/webp, trade stop side checks) | Pass | Not fuzzed |
| **API: information disclosure** | Yes (Phase 2) | health probe; `_docs_urls("prod")` disables docs/redoc/openapi + prod route index; job errors generic (tests); live headers check | **Pass** | Docs remain public in dev (by design) |
| **API: CORS** | Yes | Preflight with arbitrary origin | **Pass** | — |
| **API: HTTP method manipulation** | Source | FastAPI route method matching | Pass | Not fuzzed |
| **API: replay** | Yes | Handoff ticket replay, logout cookie replay | **Pass** | — |
| **API: race conditions (F-02, F-16)** | Yes (Phase 2) | 6-thread referral signup counts once; 8-thread 5-credit charges against a 25-credit allowance → exactly 5 win, never overspent; same-bar signal refresh free | **Pass** | Only SQLite + threads tested; PostgreSQL row-lock behaviour argued from the conditional UPDATE |
| **API: duplicate transactions** | Partially | Billing confirm creates/marks subscription by reference; no idempotency key | Source only | Needs gateway design (F-04) |
| **API: unsafe error responses** | Yes (Phase 2) | Global `ApiError` handler returns `{code, message}`; analyzer/panel job errors are now generic + logged (test) | **Pass** | Product-level `details` payloads still descriptive by design |
| **File upload** | Source + existing vision tests | Images arrive as base64 JSON (no multipart, never written to disk); MIME restricted to png/jpeg/webp; 9 MB cap; vision prompt hardened (F-13) | Pass (source) | No decompression-bomb / crafted-image fuzzing |
| **Path traversal** | Source | No filesystem path built from user input for reads/writes | Pass (source) | — |
| **Frontend headers / CSP** | Yes (live + browser, Phase 4) | Per-request nonce CSP: `script-src 'self' 'nonce-…' 'strict-dynamic'` (no `'unsafe-inline'`), `style-src 'self' 'unsafe-inline'`, object/base/form/frame locked, `connect-src 'self'`; CORP same-origin; nosniff, X-Frame-Options, Referrer-Policy, Permissions-Policy, COOP, HSTS; no `X-Powered-By`. Fresh nonce per request; 42 nonced scripts in the HTML; inline theme script ran. Headless Chrome: UI login → dashboard → terminal/profile/settings/signals with **0 page errors, 0 CSP blocks, 0 5xx** | **Pass** | `style-src 'unsafe-inline'` remains (React inline style attributes); pages now render per request (expected with nonce CSP) |
| **Frontend secrets / storage** | Source review | No secrets in `homepage/src`; session only in HttpOnly cookie | Pass | Not grepped for source maps in prod build |
| **Frontend dependencies** | Yes | `npm audit --omit=dev` | **Fail (dependency)** | `zod` high advisory — breaking fix, needs approval (N-02) |
| **WebSocket** | Yes (Phase 2, unit + source) | `/api/v1/market-data/ws`: session or `?token=` required (closes 4401 when anon unless `SPT_SMDI_ALLOW_ANON`), `Origin` validated against the allow-list (4403), subscription cap and validation, provider errors generic | **Pass** | No live multi-client WebSocket load test; correctness of the correction: this endpoint exists (earlier N/A in this table was wrong) |
| **SSE (`/markets/stream`)** | Source only | Public market data; per-connection server task | Pass (no user data) | Resource consumption not load-tested (N-06) |
| **AI: prompt injection (text)** | Source + existing mocked tests | `skills.py` untrusted-data blocks, JSON-schema read validation, model never sets levels, deterministic RiskValidator / PublishGate; `tests/engines/test_llm.py` 30 passed | Pass | No live-LLM red-team run (keys, cost, non-determinism) |
| **AI: indirect / stored injection (news)** | Source + tests | News text is untrusted data in the prompt; model output only read/explain; risk gate re-derives entry/stop/TP | Pass (source) | Live feed injection not exercised |
| **AI: image injection (F-13)** | Yes (regression test) | `test_f13_vision_prompt_marks_the_image_as_untrusted` | **Pass** | — |
| **AI: memory / lesson poisoning (F-06)** | Yes | Learning writes now `AdminUser`; test 403 for normal user | **Pass** | Shared lesson store remains global by design for staff |
| **AI: cross-user conversation leakage** | Source | Chat threads are owner-filtered (`ChatThread.user_id`) | Pass (source) | Not probed dynamically (no test added) |
| **AI: tool/function allowlist** | Source | Tools limited to allowlist; no write tools exposed to model | Pass (source) | — |
| **AI: provider key exposure** | Yes | `test_health_and_openapi_do_not_leak_secrets`; keys only in untracked `.env` | **Pass** | — |
| **AI: rate limits / cost abuse (F-07)** | Yes (unit/regression) | Anon buckets separated; `/markets/ask` limited | **Pass** | Limiter disabled under `SPT_ENV=test` |
| **Business logic: referral (F-02)** | Yes | 5 tests incl. 6-thread concurrency, one-time reward | **Pass** | Throwaway-account farming remains (F-09) |
| **Business logic: subscription (F-03/F-04)** | Yes | Trial expiry, cannot take twice, paid expiry sweep, prod confirm 403 | **Pass** | Demo confirm still works in dev/test by design |
| **Business logic: agents history (F-05)** | Yes | Scoped anon rows + live smoke | **Pass** | — |
| **Business logic: CSV export (F-12)** | Yes | Formula-leading cells neutralised | **Pass** | — |
| **Static analysis** | Yes | bandit, ruff | Pass with accepted findings (N-03/04/05) | ZAP/Burp/Semgrep unavailable |
| **Dependency audit** | Yes (Phase 3) | pip-audit (4 documented orjson ignores), npm audit (0 findings), bandit, now in CI | **Pass** | N-01 remains tracked until an orjson fix ships |
| **Secret scanning** | Partial | Repo grep for hard-coded keys; `.env` untracked and git-ignored | Pass | No gitleaks/trufflehog installed |

## 3. Test inventory (security-relevant files)

| File | Tests | Focus |
|---|---|---|
| `backend/tests/test_security_fixes.py` | 17 | F-01, F-02 ×5, F-03 ×2, F-04, F-05, F-06 ×2, F-07 ×2, F-08, F-10 ×2, F-12, F-13 (helpers updated for Phase-2 verification gates) |
| `backend/tests/test_phase2_security.py` | 16 | F-09 ×7, F-11 ×3, F-14 ×4, F-16 ×2 |
| `backend/tests/test_phase3_security.py` | 5 | F-17 demo-seed lockdown ×2, N-03 XML entity bomb, N-05 https-only provider fetch, N-06 stream caps |
| `backend/tests/test_security_probes.py` | 13 | Auth boundary (401), logout replay, cookie flags, password hashing, SQLi login + admin search, admin BFLA, IDOR trades/journal/alerts, mass assignment, CORS, health disclosure, XSS-as-JSON |
| `backend/tests/test_google_auth.py` | 17 | OAuth state, ticket, redirect origin, safe next |
| `backend/tests/test_agent_history.py` | (existing + updated) | F-05 scoping |
| `backend/tests/test_admin_expiry.py` | 15 | Plan expiry funnel + sweep |
| `backend/tests/engines/test_api.py` | learning lifecycle | F-06 admin write path |
| `backend/tests/engines/test_llm.py` | 30 | LLM validation / answer coercion |
| `backend/tests/engines/test_vision.py`, `test_vision_audit.py`, `test_vision_cross.py` | existing | Vision engine contracts (one known order-dependent flake documented in the handoff notes) |

## 4. Tools available / unavailable

| Tool | Availability | Use |
|---|---|---|
| pytest + httpx TestClient | available | dynamic tests on isolated DB |
| ruff | available | lint, clean on changed files |
| bandit 1.9.4 | installed into local venv during this test | static scan `-r app` |
| pip-audit 2.10.1 | installed into local venv during this test | Python dependency audit |
| npm audit | available (Node toolchain) | frontend dependency audit (`--omit=dev`) |
| OWASP ZAP | **not installed** | not run — would need browser/DAST setup |
| Burp Suite Community | **not installed** | not run |
| Semgrep | **not installed** | not run |
| Docker | **not installed** | no isolated network/container harness |
| SQLmap | **not installed** | manual injection probes only |
| gitleaks / trufflehog | **not installed** | manual secret grep only |

## 5. Runtime coverage (live dev probes — read-only)

| Probe | Observation |
|---|---|
| `GET http://localhost:3100/login` headers | nosniff, X-Frame-Options SAMEORIGIN, Referrer-Policy strict-origin-when-cross-origin, Permissions-Policy, COOP same-origin, HSTS max-age=31536000; `X-Powered-By: Next.js`; **no CSP** |
| `GET http://127.0.0.1:8000/api/v1/health` | 200; no secrets; no security headers on API response |
| `GET /docs`, `/openapi.json` | 200 (public in current config) |
| `POST /api/v1/markets/ask {"question": ""}` | `400 empty_question` (validation rejects before LLM) |
| `GET /api/v1/agents/history?limit=5` (anonymous) | 5 reads returned; ids matched exactly the `user_id IS NULL` rows in DB (F-05 holds live) |
| Phase 2 backend headers | `GET /api/v1/health` → `x-content-type-options: nosniff`, `referrer-policy: no-referrer`, `x-frame-options: DENY` |
| Phase 2 frontend headers | `GET localhost:3100/login` → `Content-Security-Policy` present (production policy), no `X-Powered-By` |
| Phase 2 browser check | headless Chrome `/login` → demo sign-in → `/dashboard`: `errors` empty, no CSP `Refused to …` console lines, no 5xx |
| Phase 2 screenshot | `shots/phase2-profile.png` — profile page renders styled under the CSP |

## 6. Known test limitations (honest list)

1. No DAST/browser scanner; XSS/CSRF/clickjacking verdicts rest on React escaping, cookie flags, CORS and source review.
2. Limiter is disabled in `SPT_ENV=test`, so rate-limit behaviour is verified by code review and a `client_ip()` unit test, not by exhausting buckets.
3. Real Google consent, payment provider and LLM providers are mocked (mocked unit tests cover the LLM contract).
4. Proxy-aware limiting (F-08) cannot be exercised locally (no Vercel/Render hop).
5. The full backend suite includes one pre-existing order-dependent vision test (`tests/engines/test_vision.py::test_engine_snaps_the_stop_to_the_level_from_the_image`) and an intermittent `tests/test_api.py::test_same_candle_is_cached` that have flaked in earlier full runs; both passed in the final 1240-test run. Neither assertion was weakened.
7. CSP is enforced with `script-src 'unsafe-inline'` for now: the live browser check proves the app works under it, but a script injection inside the page would still execute — nonce-based CSP is tracked as the next hardening step.
8. SMTP delivery of verification mail was not exercised (no mail server here); the API path, lockout and expiry are tested, the SMTP call itself is presentation-only.
6. Uncommitted concurrent work exists in the working tree; findings were verified against file contents at test time.
