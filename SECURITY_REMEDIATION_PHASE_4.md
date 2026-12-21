# SABAY ANALYTICS — Security Remediation, Phase 4 (stronger hardening)

- Date: 2026-12-18 (GMT+7)
- Trigger: "make security strong — cannot be hacked" pass after Phase 3.
- Scope: the remaining browser-side hole (**strict nonce CSP**), plus account-level
  hardening this pass added: **audit trail (F-18)**, **password policy (F-19)**,
  **request body-size limit (F-20)**, extra response headers.

---

## 1. Strict nonce-based CSP — `script-src` no longer allows `'unsafe-inline'`

### Before
The frontend policy was `script-src 'self' 'unsafe-inline'` (the theme /
extension-strip inline boot scripts + Next hydration needed it). Any HTML/JS
injection inside the page would therefore still execute.

### Now
- **`homepage/src/proxy.ts`** (Next 16's replacement for `middleware.ts`):
  mints a fresh random nonce per page request, builds the policy
  `script-src 'self' 'nonce-<nonce>' 'strict-dynamic'` (plus `'unsafe-eval'`
  only in dev), sets it on the request **and** the response, and passes the
  nonce to the renderer in `x-nonce`. Next.js reads the CSP from the request
  headers and stamps the same nonce on all of its own scripts. Static assets
  and `/api/*` are excluded from the matcher.
- **`homepage/src/app/layout.tsx`**: reads `x-nonce` and applies it to the two
  inline boot scripts (`THEME_SCRIPT`, `STRIP_EXTENSION_ATTRS`). The layout is
  now async and pages render per request (expected with nonce CSP).
- **`homepage/next.config.mjs`**: the static CSP was removed (it would have
  clashed with the per-request one); added `Cross-Origin-Resource-Policy:
  same-origin` and `X-Permitted-Cross-Domain-Policies: none`.
- Kept: `style-src 'self' 'unsafe-inline'` (React sets inline `style`
  attributes, which nonces cannot cover), `object-src 'none'`, `base-uri
  'self'`, `form-action 'self'`, `frame-ancestors 'self'`, `connect-src 'self'`.
- Security headers on the API (`app/main.py`) also gained
  `Cross-Origin-Resource-Policy: same-origin` and
  `X-Permitted-Cross-Domain-Policies: none`.

### Verified live (headless Chrome, demo account)
- CSP header carries a fresh nonce per request (two requests → two different
  nonces); 42 script tags in the HTML carry the same nonce.
- `/login` loads, UI sign-in → `/dashboard`; `/terminal`, `/profile`,
  `/settings`, `/signals` all load with **0 page errors, 0 CSP "Refused to …"
  console lines, 0 5xx**.
- Inline theme script ran (`data-theme="light"` set by the nonced script).
- **Regression caught by this check:** the new 10-character policy had been
  applied to sign-in too, blocking short legacy passwords (the demo login).
  Fixed: the 10-char policy is for sign-up only; sign-in accepts existing
  passwords. Re-verified end to end.

---

## 2. F-18 (new) — Security audit trail

- New `app/services/audit.py` + `audit_log` table usage (the table already
  existed, nothing wrote to it).
- Recorded events: `register`, `login`, `login_failed` (email + IP), `logout`,
  `verify_sent`, `email_verified`, `trial_started`, `subscription_paid`,
  `account_deleted`, `admin_user_patch` (admin id + target + what changed).
  Failed logins are **committed before raising** so the error rollback cannot
  discard the row. Audit rows never contain passwords, tokens or codes.
- New staff-only endpoint `GET /api/v1/admin/audit?limit=&user_id=` (AdminUser;
  403 for normal users, 401 anonymous) so the owner can see what happened.
- Tests: `test_login_failures_and_successes_are_audited`,
  `test_admin_actions_are_audited_and_the_audit_log_is_staff_only`.

## 3. F-19 (new) — Stronger registration password policy

- `RegisterIn`: minimum **10 characters**, must contain a letter and a digit,
  common-password list rejected (`schemas.py::_check_password`).
- `min_password` config aligned to 10.
- Frontend `auth-form.tsx`: placeholder, minLength, checklist and validation
  follow the same rule (sign-up only — sign-in still accepts old passwords).
- Test: `test_registration_rejects_weak_passwords`.

## 4. F-20 (new) — Request body-size limit

- `app/main.py` `_BodyLimitMiddleware` (pure ASGI): buffered replay up to the
  cap; `Content-Length` over the cap is rejected immediately with `413
  payload_too_large` (new `STATUS["payload_too_large"] = 413`).
- Caps: **1 MiB** for normal POST/PUT/PATCH bodies; **12 MiB** for the
  chart-analyzer screenshot routes (base64 image in JSON). A denied body never
  reaches a handler (protects memory and JSON parsing from huge payloads).
- Test: `test_oversized_request_bodies_are_rejected_with_413`.

## 5. Extra headers test

`test_api_responses_carry_corp_and_cross_domain_policy_headers`.

---

## 6. Test summary

| Run | Result |
|---|---|
| `tests/test_hardening.py` (new) | **5 passed** |
| Full backend suite `pytest -o addopts=""` | **1256 passed · 0 failed** (166.05 s) |
| `ruff check` on every file touched | clean |
| `tsc --noEmit` | clean |
| Frontend production build + start | success (30/30 pages, `ƒ Proxy (Middleware)`) |
| Headless-Chrome live checks (login, dashboard, terminal, profile, settings, signals) | no errors, no CSP blocks, no 5xx |

## 7. Final full-suite result

**1256 passed · 0 failed · 1 warning** in 166.05 s (includes the 5 new
`tests/test_hardening.py` tests and all earlier security suites).

## 8. Files changed in this phase

`backend/app/services/audit.py` (new), `backend/app/api/auth.py`,
`backend/app/api/account.py`, `backend/app/api/admin.py`, `backend/app/schemas.py`,
`backend/app/core/config.py`, `backend/app/core/errors.py`, `backend/app/main.py`,
`backend/tests/test_hardening.py` (new), `homepage/src/proxy.ts` (new),
`homepage/src/app/layout.tsx`, `homepage/next.config.mjs`,
`homepage/src/components/auth/auth-form.tsx`, `SECURITY_REMEDIATION_PHASE_4.md`.

## 9. What is still not perfect (updated honest list)

1. **`style-src 'unsafe-inline'`** remains — required by React inline style
   attributes; styles are not executable code.
2. **Owner-side production settings** still needed on Render:
   `SPT_TRUST_PROXY_HEADERS=1`, `SPT_SMTP_*` (verification mail), optional
   `SPT_DEMO_PASSWORD`; redeploy backend + frontend.
3. **N-01** `orjson 3.13.0` advisories (transitive, unused by Sabay code, no
   fixed release yet; CI ignores them explicitly).
4. **Legacy accounts** created before Phase 2 keep `email_verified=True`; no
   forced re-verification; mailbox squatting at registration remains (not a
   takeover).
5. **No 2FA and no password-reset flow** — product features, not known
   vulnerabilities.
6. A strong security posture is a process, not a one-off: run the security CI
   job, keep dependencies pinned/updated, and re-test after every deploy.
