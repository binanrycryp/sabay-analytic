# SABAY ANALYTICS — Remediation Phase 5 + backlog close-out

- Date: 2026-12-18 (GMT+7)
- Scope: the "do all next steps" pass — every code-actionable open item from the
  security backlog and earlier hand-offs, done in one pass.
- Verification: backend suite **1288 passed · 0 failed** (200.7 s); `ruff check app`
  clean (0 errors); frontend `tsc --noEmit` clean; production Next build OK; live
  browser check of the new flows; backend restarted with the new code.

---

## 1. Self-service account security (new)

### Password change — `POST /api/v1/auth/password/change`
- Requires the **current password**; the new password goes through the F-19
  policy (≥10 chars, letters + digits, not a common cliché).
- Signs out **every other session**; the current device stays signed in.
- Audit event `password_changed`. UI: Settings → Password card.

### Self-service password reset — `POST /api/v1/auth/password/forgot` + `/auth/password/reset`
- Reuses the 6-digit e-mail code table (`EmailVerification`, SHA-256 stored,
  15-minute TTL, 5 wrong attempts → lock, single live code per purpose).
- `forgot` answers the **same way** for known and unknown addresses
  (`{requested: true, delivery: …}`) so it is not an account oracle.
  Rate limits: 10 / 15 min per IP, 3 / 15 min per address.
- `reset` verifies the code, writes the new password hash (policy-checked),
  revokes **all** sessions, consumes the code (no replay), and audits
  `password_reset`. In non-production the response carries `debug_code` so the
  flow works without SMTP; production never returns it.
- Delivery is via the existing `SPT_SMTP_*` mailer (`send_code(... purpose="password_reset")`).
- UI: the "Forgot password?" panel on `/login` now runs the real two-step reset
  (request code → code + new password) instead of the old "handled by the desk team" text.

### RT-06 — weak legacy password upgrade prompt (FIXED)
- `User.password_weak` is computed at every successful login from the submitted
  password against the current policy and persisted. `/me` and `/profile` expose
  `password_weak`.
- The Settings page shows an amber warning on weak/legacy passwords
  ("Your password is from an older policy and can be guessed quickly. Change it
  below to protect the account.") — verified live: the demo account `demo1234`
  is flagged and the banner renders.
- Changing or resetting the password clears the flag.

### E-mail two-factor sign-in (2FA) — for staff and any account
- `POST /auth/2fa/send` → e-mails a 6-digit code (5 / hour); `POST /auth/2fa/confirm`
  turns it on; `POST /auth/2fa/disable` requires the account **password** again.
- Login with 2FA on: password accepted → **no session is issued** →
  `{two_factor_required: true, email, delivery, expires_in}`. The session is only
  created by `POST /auth/2fa/verify {email, code}` after the e-mailed code
  (same 5-attempt lock + 10 / 10 min per address / 20 per IP limits) is consumed.
- Audit events: `two_factor_code_sent`, `two_factor_enabled`, `two_factor_disabled`,
  `login_2fa_challenge`, `login_2fa`. `/me`, `/profile` and admin rows expose
  `two_factor_enabled`; `/admin/audit` shows the events.
- UI: Settings → Two-factor sign-in card (enable → code → confirm; turn off with
  password); `/login` shows the code step when the server answers
  `two_factor_required`.
- Delivered by e-mail (no authenticator app needed); works with the same SMTP
  relay as verification codes. In dev without SMTP the `debug_code` lets the flow
  be completed.

### Audit log viewer — admin console
- New **Security events** panel on `/admin` (staff only): time in Cambodia time
  (GMT+7), event, account id, detail — last 100 rows from `GET /api/v1/admin/audit`.

---

## 2. Plan-expiry reminder (3 days before a granted plan ends)
- `app/services/plan_expiry.py`: new `reminders_due()` + `sweep_reminders()`,
  run hourly in the existing lifespan loop right after the expiry sweep.
- Reminds accounts whose staff-granted plan ends within **3 days** by e-mail
  (when `SPT_SMTP_*` is configured) and/or Telegram (when the account linked a
  chat and `notify_telegram` is on).
- Stamped per expiry (`users.plan_reminded_at`) so it is sent **once**; changing
  the expiry in the admin console clears the stamp for a fresh reminder. An
  expiry more than 3 days away is not reminded.

---

## 3. Hardening follow-ups from the brute-force pass
- **RT-02 closed:** `/markets/candles?symbol=…` and `/markets/quotes?symbol=…`
  now answer **400 `bad_request`** for an unknown instrument instead of silently
  returning XAUUSD. `/quotes?symbol=…` also filters to that instrument.
- **Limiter map growth:** `rate_limit()` prunes expired windows when the bucket
  exceeds 256 keys, so random e-mail keys cannot grow the map forever.

---

## 4. Housekeeping
- **Dead code removed:** `homepage/src/components/app/terminal/ai-console.tsx`
  (no imports anywhere).
- **Ruff clean across the whole backend app:** the 11 pre-existing errors in
  `services/candidates.py`, `counter.py`, `intel.py`, `snapshot.py` (long lines,
  nested `if`, ternary suggestions, `typing.Iterable` → `collections.abc`) are
  fixed — `ruff check app` now passes with zero findings.
- **Chart price tags thinned:** the ENTRY/SL/TP1/TP2 plates on the candle chart
  went from 13 px/9 px type to 10 px/8 px with a lighter plate and a 10 px
  collision gap, so they no longer compete with the slim position card.
- **Backend restart note:** the local backend (`:8000`) was restarted with
  `--no-proxy-headers`; the DB migration added `users.two_factor_enabled`,
  `users.password_weak`, `users.plan_reminded_at` and
  `email_verifications.purpose` via `_ADDED_COLUMNS`.

---

## 5. Tests added
`backend/tests/test_selfservice_security.py` — **13 tests**:
password change (wrong/weak/ok + other-session revocation), reset flow
(unknown-address parity, code reset + session revocation, code lockout),
RT-06 weak flag on login + cleared by upgrade, 2FA enrollment, login challenge,
disable-with-password, verify refusal for non-2FA accounts, expiry reminder
once/cleared on date change, symbol validation 400, limiter pruning.

Evidence: full suite **1288 passed · 0 failed**; `ruff check app` clean;
`tsc --noEmit` clean; `next build` OK; live browser: `/login` forgot-password
step 2 shows the dev code hint, demo sign-in works, `/settings` shows the weak
password banner + Password + Two-factor panels with no console errors.

---

## 6. Still open (owner-only or product decisions — cannot be done from here)
| Item | Who | Why |
|---|---|---|
| Set Render env: `SPT_TRUST_PROXY_HEADERS=1`, `SPT_SMTP_*`, optional `SPT_DEMO_PASSWORD`; redeploy backend + frontend | Owner | production credentials/settings |
| Decide on a real payment gateway (F-04 full) | Owner | product/billing |
| Broker-account integration / connect-broker flow replacing plan chooser | Owner | external broker API + credentials, product design |
| `style-src 'unsafe-inline'` in CSP | Accepted risk | React inline style attributes; styles are not executable |
| N-01 `orjson` advisories | Accepted risk | no fixed release; unused by Sabay code; CI ignores tracked |
| 2FA via authenticator app (TOTP) instead of e-mail | Backlog | e-mail 2FA implemented; TOTP is a follow-up if wanted |
| Legacy accounts keep `email_verified=True`; mailbox squatting at registration | Accepted risk | documented previously |
