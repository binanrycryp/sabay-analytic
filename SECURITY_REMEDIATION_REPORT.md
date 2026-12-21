# SABAY ANALYTICS — Security Remediation Report

- Date: 2026-12-18 (GMT+7)
- Companion documents: `SECURITY_AUDIT_REPORT.md` (original findings, preserved),
  `SECURITY_PENETRATION_TEST_REPORT.md` (testing evidence),
  `SECURITY_REMEDIATION_PHASE_1.md` (F-01 + F-02 deep dive),
  `SECURITY_TEST_COVERAGE.md` (coverage matrix).
- Environment: local repository, isolated throw-away test SQLite database for
  every dynamic test; no production data or third-party service touched.
- **Phase 2 (F-09, F-11, F-14, F-16 + N-07) is documented in
  `SECURITY_REMEDIATION_PHASE_2.md`; Phase 3 (F-17, F-15, N-02, N-03, N-05,
  N-06) in `SECURITY_REMEDIATION_PHASE_3.md`; Phase 4 (strict nonce CSP, F-18
  audit trail, F-19 password policy, F-20 body-size limit) in
  `SECURITY_REMEDIATION_PHASE_4.md`; the red-team harness and findings in
  `SECURITY_REDTEAM_REPORT.md`.** This report is updated to the final state.

## 1. Status board

Allowed statuses: CONFIRMED · FIXED · RETESTED — PASS · PARTIALLY FIXED ·
NEEDS APPROVAL · NOT REPRODUCIBLE · NOT TESTED · ACCEPTED RISK.

| ID | Severity | Status | Regression evidence |
|---|---|---|---|
| F-01 | High | **FIXED · RETESTED — PASS** | `test_google_auth.py` 17 pass (3 new malicious-origin tests) + `test_security_fixes.py::test_f01_*` |
| F-02 | High | **FIXED · RETESTED — PASS** | `test_security_fixes.py` 5 F-02 tests (self-increment, once-per-account, reward-to-referrer, one-time reward, 6-thread concurrency) |
| F-03 | Medium | **FIXED · RETESTED — PASS** | `test_f03_trial_expires_and_cannot_be_taken_twice`, `test_f03_paid_period_ends_at_subscription_expiry` |
| F-04 | Medium | **FIXED · RETESTED — PASS** | `test_f04_billing_confirm_is_refused_in_prod` (403 in `SPT_ENV=prod`; demo path unchanged in dev/test) |
| F-05 | Medium | **FIXED · RETESTED — PASS** | `test_f05_anonymous_history_returns_only_desk_wide_rows` + `tests/test_agent_history.py`; live anonymous smoke shows only `user_id IS NULL` rows |
| F-06 | Medium | **FIXED · RETESTED — PASS** | `test_f06_*` (2 tests), `tests/engines/test_api.py` learning lifecycle promoted to staff |
| F-07 | Medium | **FIXED · RETESTED — PASS** | `test_f07_*` (2 tests; anon buckets separated, `/markets/ask` limited) |
| F-08 | Medium | **PARTIALLY FIXED — deployment action required** | `test_f08_client_ip_uses_forwarded_header_only_when_trusted`; live traffic through the proxy cannot be tested locally. Set `SPT_TRUST_PROXY_HEADERS=1` on Render |
| F-09 | Medium | **FIXED · RETESTED — PASS** (Phase 2) | `tests/test_phase2_security.py` 7 F-09 tests: verify code flow, lockout, expiry, pre-hijack refused then allowed after verify, connect-Google session binding, identity-theft refusal, trial/referral gates |
| F-10 | Low | **FIXED · RETESTED — PASS** | `test_f10_analyzer_job_is_owner_only`, `test_f10_panel_job_is_owner_only` |
| F-11 | Low | **FIXED · RETESTED — PASS** (Phase 2) | `POST /charts/annotations/explain`, `POST /engines/learning/memory/refresh`, read-only `GET /promo` + `POST /promo/code`; 3 tests + frontend explain POST |
| F-12 | Low | **FIXED · RETESTED — PASS** | `test_f12_admin_csv_neutralises_formula_cells` |
| F-13 | Low | **FIXED · RETESTED — PASS** | `test_f13_vision_prompt_marks_the_image_as_untrusted` |
| F-14 | Info/Low | **FIXED · RETESTED — PASS** (Phase 2 + Phase 4 strict CSP) | docs/redoc/openapi + route index off in prod; API security headers; generic job errors; WS origin check; `poweredByHeader: false`; **Phase 4: per-request nonce CSP (`script-src 'self' 'nonce-…' 'strict-dynamic'`, no `'unsafe-inline'`) via `src/proxy.ts` + nonced inline boot scripts, live-verified in headless Chrome (0 CSP blocks; login → dashboard → terminal/profile/settings/signals clean)** |
| F-15 | Info/Low | **FIXED · RETESTED — PASS** (Phase 3) | exact pins in `requirements.txt`; CI `security` job runs `pip-audit`, `bandit`, `npm audit`; local runs clean |
| F-16 | Info/Low | **FIXED · RETESTED — PASS** (Phase 2) | atomic conditional UPDATE in `charge_credits`, `consume_signal`, `consume_analyzer_read`, `consume_screenshot`; 2 tests incl. 8-thread concurrency |
| N-01 | Medium | **CONFIRMED (open, no fix published)** | `orjson 3.13.0` — `PYSEC-2026-4403/4404/4405/4406`, no fixed version available (transitive via `pysignalr`; Sabay code does not call `orjson`) |
| N-02 | High (dep) | **FIXED · RETESTED — PASS** (Phase 3) | `zod` was unused in `src/` — removed from `package.json`; `npm audit --omit=dev` → 0 vulnerabilities; build clean |
| N-03 | Low | **FIXED · RETESTED — PASS** (Phase 3) | `defusedxml` in `news.parse_feed`; entity-bomb test returns `[]`, normal feed parses |
| N-04 | Info | **ACCEPTED RISK** | `hashlib.sha1` used only as in-memory cache keys (bandit B324 ×5) |
| N-05 | Low | **FIXED · RETESTED — PASS** (Phase 3) | https-only scheme guard before `urlopen` (+ `# nosec B310` at the call sites); test refuses `file:`, `http:`, `ftp:` |
| N-06 | Low | **FIXED · RETESTED — PASS** (Phase 3) | SSE stream capped at 4 per client / 64 total (429 beyond); slot released in `finally`; test |
| N-07 | Info | **FIXED · RETESTED — PASS** (Phase 2) | `poweredByHeader: false`; live header check confirms the header is gone |
| N-01 | Medium | **ACCEPTED RISK (tracked)** | `orjson 3.13.0` via `pysignalr`; no fixed release exists; Sabay code never calls `orjson`; CI ignores the 4 IDs explicitly |
| **F-17** | High in a live deploy | **FIXED · RETESTED — PASS** (Phase 3) | public README demo password is no longer seeded in prod and any existing demo login using it is locked on boot (or rotated to `SPT_DEMO_PASSWORD`); 2 tests |
| **F-18** | Hardening | **FIXED · RETESTED — PASS** (Phase 4) | audit log records register/login/login_failed/verify/trial/paid/delete/admin patches; staff-only `GET /api/v1/admin/audit`; 2 tests |
| **F-19** | Hardening | **FIXED · RETESTED — PASS** (Phase 4) | registration password ≥ 10 chars, letters + digits, common-password list; sign-in unaffected; 1 test + frontend form aligned |
| **F-20** | Hardening | **FIXED · RETESTED — PASS** (Phase 4) | request body cap 1 MiB (12 MiB on chart-analyzer uploads) with 413 envelope; 1 test |
| **RT-01** | Low | **FIXED · RETESTED — PASS** (red-team pass) | wrong HTTP method on a route returned 500; `http_error_handler` now keeps 405/413/415 (and 4xx) statuses; 1 red-team test + live check |
| **RT-04** | Medium | **FIXED · RETESTED — PASS** (brute-force pass) | login timing revealed existing vs unknown e-mail (133 ms vs 8 ms, x15.8); unknown e-mail now verifies a dummy scrypt hash (137 ms vs 129 ms, x1.1); 1 test |
| **RT-05** | High | **FIXED · RETESTED — PASS** (brute-force pass) | uvicorn's default proxy-header trust let 22 rotated X-Forwarded-For logins bypass the per-IP limiter; `--no-proxy-headers` added to watchdog/start-all/render.yaml; retest 429 at attempt 21 |
| **RT-06** | Medium | **FIXED · RETESTED — PASS** (Phase 5) | legacy weak password guessed on attempt 6 before the 10/min per-e-mail lock; `users.password_weak` flagged at login, Settings shows an upgrade prompt, password change/reset clears it; 2 tests |
| **Phase 6** | Hardening | **DONE** (Phase 6) | persistent progressive login lockout (DB, 10 failures → 5 min … cap 2 h, e-mail + IP keys), `Retry-After` header + countdown on 429, signup 20/h + forgot 30/h IP caps, honeypot on login/register/forgot/reset, dormant Cloudflare Turnstile (off without keys); 10 tests |
| **RT-02** | Info | **FIXED** (Phase 5) | unknown symbol on `/markets/candles` / `/markets/quotes` answered XAUUSD; now 400 `bad_request`; 1 test |

No Critical finding is open. **High findings F-01 and F-02 are fixed and
retested.** The only High-severity item still open is the frontend dependency
advisory N-02 (`zod`), which needs a breaking-major upgrade approval.

---

## 2. Remediation detail (F-01 … F-13)

### F-01 — Google OAuth redirect takeover (High)
- **Root cause:** `_origin_of()` read `Origin`/`Referer`; `_pack_state` stored it in the OAuth state cookie; `_frontend(path, origin)` used it as the callback redirect base → the one-time handoff ticket could be sent to an attacker domain.
- **Files:** `backend/app/api/google.py`; `backend/tests/test_google_auth.py`.
- **Remediation:** deleted `_origin_of`/`_stored_origin`, state cookie now `{state, next}` only (legacy `o` ignored), redirects always use `settings.frontend_url`, state HMAC and one-time ticket untouched, IP limit `gstart:<ip>` 20/60 s added.
- **Before/after:** old tests asserted redirect-to-`Origin` (vulnerable); new tests assert `Origin`/`Referer`/stored origin are ignored and the happy path still issues the ticket at `frontend_url`. **17 passed**.

### F-02 — Referral self-increment to Premium (High)
- **Root cause:** `/promo/referral` incremented the caller's own `Referral.signups` and promoted the caller to `vip` at 30; no code, no distinct accounts, no concurrency guard.
- **Files:** `backend/app/api/account.py`, `backend/app/models.py` (`ReferralSignup`, `Referral.rewarded_at`), `backend/app/schemas.py` (`ReferralIn.code`), `backend/app/core/db.py` (`_ADDED_COLUMNS` migration entry), `backend/tests/test_security_fixes.py`.
- **Remediation:** code required (404 unknown, 400 self), one row per `(referral, user)` via unique constraint, insert in a `SAVEPOINT` with `IntegrityError` swallowed as "already counted", SQL-side counter increment, `COUNT(*)` as source of truth, reward paid to the **referrer** and at most once through a conditional `UPDATE … WHERE rewarded_at IS NULL`.
- **Tests:** 5 (self-increment ×30 → 400; counts once; reward to referrer; reward cannot be claimed twice after downgrade; 6 concurrent POSTs count once). All pass.

### F-03 — Trial / subscription expiry (Medium)
- **Root cause:** trial never set `plan_expires_at`; `confirm_paid` never carried `Subscription.expires_at` into the quota funnel; nothing enforced an end date.
- **Files:** `backend/app/api/account.py` (plus existing `limits_for()` / hourly `sweep_expired`).
- **Remediation:** `/promo/trial` sets `plan_expires_at = ends_at`, returns `expires_at`, and 409s on a second trial; `/billing/confirm` sets `plan_expires_at = sub.expires_at`; `limits_for()` already treats an expired date as Free on every route.

### F-04 — Billing confirm without payment verification (Medium)
- **Root cause:** `POST /billing/confirm` marked any subscription paid from a client-supplied reference.
- **Remediation:** the demo confirm now raises `403` when `SPT_ENV=prod`; dev/test demo flow kept (and documented in `DEPLOY.md`). A real gateway callback is still required to enable self-service upgrades in production.

### F-05 — Agent history privacy leak (Medium)
- **Root cause:** `agent_history.recent()` only filtered by `user_id` when one was provided; anonymous `GET /agents/history` therefore returned every account's reads.
- **Files:** `backend/app/services/agent_history.py`.
- **Remediation:** `user_id is None` now filters `user_id IS NULL` (desk-wide rows only). Verified live against the dev server (returned ids equal the null-owner rows).

### F-06 — Global lesson poisoning / engine signal overwrite (Medium)
- **Root cause:** learning write routes accepted any signed-in user; lessons feed the global LLM prompt memory.
- **Files:** `backend/app/api/engines.py`.
- **Remediation:** `POST /learning/lessons`, `/learning/signals`, `/signals/{id}/outcome`, `/signals/{id}/investigate` now take `AdminUser`; writes record `user_id=admin.id`; `learning_change_proposal` stays user-level. Learning lifecycle test promotes its fixture to staff.

### F-07 — Anonymous LLM abuse (Medium)
- **Root cause:** `/markets/ask` had no limiter; anonymous callers shared the signed-in limiter buckets.
- **Files:** `backend/app/api/markets.py`, `backend/app/api/agents.py`.
- **Remediation:** anonymous callers use `anon:<route>` buckets (`anon:analyze:…`, `anon:panel:…`, `anon:best:…`, `anon:news:analyze`, `anon:event:…`, `anon:agents:…`); `/markets/ask` gains `ask:{user.id}` / `anon:ask`.

### F-08 — Proxy-aware rate limiting (Medium) — code done, deploy action
- **Root cause:** `request.client.host` behind Next/Vercel is the proxy address → one shared bucket for every user.
- **Files:** `backend/app/core/config.py` (`trust_proxy_headers`, env `SPT_TRUST_PROXY_HEADERS`), `backend/app/core/deps.py` (`client_ip()`), `backend/app/api/auth.py`, `backend/app/api/google.py`, `backend/app/api/desk.py`, `backend/.env.example`.
- **Remediation:** `client_ip()` reads the **last** `X-Forwarded-For` entry (the one the trusted proxy appended) only when `SPT_TRUST_PROXY_HEADERS=1`; otherwise falls back to `request.client.host`. Added a per-e-mail login throttle (10/min) in addition to the per-address bucket so one attacker cannot lock everyone out. Test: `test_f08_client_ip_uses_forwarded_header_only_when_trusted`.
- **Deployment action:** `SPT_TRUST_PROXY_HEADERS=1` on Render.

### F-10 — Job polling ownership (Low)
- **Root cause:** analyzer/panel job dicts didn't store an owner; any id could poll the result.
- **Files:** `backend/app/api/desk.py`, `backend/app/api/markets.py`.
- **Remediation:** jobs store `user_id`; mismatched or anonymous callers of a user-owned job get `404` / `unknown_job` (`panel_status` gained `OptionalUser`). Anonymous ownerless jobs stay readable by id.

### F-12 — CSV formula injection (Low)
- **Root cause:** admin export wrote `User.name` etc. verbatim; leading `= + - @ tab CR` runs in Excel/Sheets.
- **Files:** `backend/app/api/admin.py`.
- **Remediation:** `_cell()` prefixes `'` to any string starting with those characters.

### F-13 — Vision prompt injection (Low)
- **Root cause:** `READING_SYSTEM` did not state that the image is untrusted data.
- **Files:** `backend/app/engines/llm/vision.py`.
- **Remediation:** added the untrusted-data instruction (matching `skills.py`). The model still never sets levels — the desk re-derives them.

---

## 3. Files changed (security work)

| File | Change |
|---|---|
| `backend/app/api/google.py` | F-01: redirect base fixed; state cookie without origin; gstart limiter uses `client_ip` |
| `backend/app/api/account.py` | F-02 referral rewrite (code, savepoint, SQL counter, one-time reward), F-03 trial/confirm expiry, F-04 prod gate |
| `backend/app/api/admin.py` | F-12 CSV cell neutralisation |
| `backend/app/api/agents.py`, `backend/app/api/markets.py` | F-07 anon buckets + `/markets/ask` limiter; F-10 panel job ownership |
| `backend/app/api/engines.py` | F-06 admin-only learning writes |
| `backend/app/api/desk.py` | F-10 analyzer job ownership; F-08 limiter key |
| `backend/app/api/auth.py` | F-08 `client_ip` + per-e-mail login throttle |
| `backend/app/services/agent_history.py` | F-05 null-user scoping |
| `backend/app/engines/llm/vision.py` | F-13 untrusted-data instruction |
| `backend/app/models.py`, `backend/app/schemas.py`, `backend/app/core/db.py` | F-02 `ReferralSignup`, `Referral.rewarded_at`, `ReferralIn.code`, `_ADDED_COLUMNS` entry; F-03 schema/plan fields |
| `backend/app/core/config.py`, `backend/app/core/deps.py` | F-08 `trust_proxy_headers`, `client_ip()` |
| `backend/tests/test_google_auth.py` | F-01 malicious-origin tests replacing the old vulnerable assertions |
| `backend/tests/test_security_fixes.py` (new) | 17 regression tests F-01…F-13 |
| `backend/tests/test_security_probes.py` (new) | 13 dynamic security probes |
| `backend/tests/engines/test_api.py` | learning lifecycle fixture promoted to staff (F-06) |
| `DEPLOY.md`, `backend/.env.example` | prod billing note, referral contract, `SPT_TRUST_PROXY_HEADERS` |
| `SECURITY_AUDIT_REPORT.md` | appended §10 remediation status (original findings preserved) |
| `SECURITY_REMEDIATION_PHASE_1.md`, `SECURITY_PENETRATION_TEST_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `SECURITY_TEST_COVERAGE.md` | this documentation set |

---

## 4. Regression test evidence

| Suite | Result |
|---|---|
| `pytest tests/test_security_fixes.py -o addopts=""` | **17 passed** |
| `pytest tests/test_security_probes.py -o addopts=""` | **13 passed** |
| `pytest tests/test_google_auth.py -v` | **17 passed** |
| Full backend suite `PYTHONPATH=. pytest -o addopts=""` (after red-team pass) | **1299 passed, 0 failed** — includes `test_security_fixes.py` (17), `test_phase2_security.py` (16), `test_phase3_security.py` (5), `test_hardening.py` (5), `test_redteam.py` (14), `test_security_probes.py` (13), brute-force pass, Phase 5 self-service security (13) |
| Frontend `tsc --noEmit` + production build + live headless-Chrome check | clean / success / no console or CSP errors (Phase 2) |
| `ruff check` on all security-touched files | **All checks passed** |
| `bandit -r app` (46 677 LOC) | 5 High (all B324 sha1 cache keys, accepted N-04), 3 Medium (B324 ×…, B314 RSS XML N-03, B310 ×2 N-05), 30 Low (B101 asserts / B112 best-effort excepts) |
| `pip-audit -r requirements.txt` | 4 advisories, 1 package: `orjson 3.13.0` (no fix versions) — N-01 |
| `npm audit --omit=dev` (homepage) | 1 high: `zod <4.6.6` (fix requires breaking zod 4) — N-02 |

Historical note: two earlier full-suite runs showed transient failures
(`test_agent_history`, `test_same_candle_is_cached`, concurrency test) while the
working tree was being edited concurrently by another session; on a settled
tree the full suite passed (1219 at end of Phase 1; 1240 after Phase 2), and
the three passed in isolation as well.

---

## 5. Retest summary — before vs after

| Finding | Before | After |
|---|---|---|
| F-01 | `Origin`/`Referer` set the OAuth redirect base (old tests asserted it) | evil Origin/Referer/legacy cookie → redirect stays on `frontend_url`; happy path still works |
| F-02 | 30 self-POSTs → `plan="vip"` | 30 self-POSTs → `400`; counted once per distinct account; reward one-time to referrer; 6 concurrent posts count once |
| F-03 | trial/paid never expired | `plan_expires_at` set; expired plan reads as Free on every route via `limits_for()` |
| F-04 | `billing/confirm` always succeeded | `403` in `SPT_ENV=prod` |
| F-05 | anon history returned all users' reads | only `user_id IS NULL` rows |
| F-06 | any user wrote lessons/signal outcomes | `403` for non-staff |
| F-07 | `/markets/ask` unlimited; anon shared buckets | limited; anon has own buckets |
| F-08 | one login bucket for all behind proxy | configurable `client_ip()`; per-email throttle; needs `SPT_TRUST_PROXY_HEADERS=1` |
| F-10 | any job id readable | owner-only (`404` otherwise) |
| F-12 | CSV formula active | prefixed with `'` |
| F-13 | image could instruct the vision model | prompt declares image untrusted |

---

## 6. Remaining risks (open)

1. **F-08 (Medium) — deployment action** — proxy-aware limiter code is done and
   unit-tested; `SPT_TRUST_PROXY_HEADERS=1` still has to be set on Render.
2. **F-09 SMTP (deployment action)** — without `SPT_SMTP_*` production users
   cannot self-verify their e-mail (staff admin toggle / Google connect remain).
3. **CSP:** `script-src` is now strict/nonce-based (Phase 4). `style-src` keeps
   `'unsafe-inline'` because React sets inline style attributes (styles are not
   executable code).
4. **N-01 (Medium, dependency)** — `orjson 3.13.0` advisories with no fixed
   release yet (transitive via `pysignalr`; Sabay code does not call `orjson`);
   CI tracks it with explicit ignores.
5. **F-09 legacy flags** — accounts created before Phase 2 keep
   `email_verified=True`; mailbox squatting at registration (not a takeover)
   remains possible.
6. **No 2FA and no password-reset flow** — product features, not known
   vulnerabilities.

## 7. Manual deployment actions

| Action | Where | Why |
|---|---|---|
| Restart backend so `init_db()` adds `referrals.rewarded_at` and creates `email_verifications` | Render / local | F-02, F-09 |
| Set `SPT_TRUST_PROXY_HEADERS=1` | Render env | F-08 — limits become per real client |
| Configure `SPT_SMTP_HOST/PORT/USERNAME/PASSWORD/FROM` | Render env | F-09 — self-service verification codes; without it staff confirm via the admin console or users connect Google |
| Keep `SPT_ENV=prod` | Render (`render.yaml`) | F-04 (demo billing confirm refused), F-14 (docs off, no `debug_code`) |
| Redeploy frontend (new build) | Vercel / local | CSP + `poweredByHeader: false`, explain POST, profile verify UI, admin verify chip |
| Set `SPT_DEMO_PASSWORD` (optional) — otherwise the public demo login is locked on the next prod boot (F-17) | Render env | F-17 |
| Decide on payment gateway | Owner | F-04 full |
