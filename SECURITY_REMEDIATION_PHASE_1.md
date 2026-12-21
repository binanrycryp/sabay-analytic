# SABAY ANALYTICS — Security Remediation, Phase 1

**Scope of this phase (per the Phase 7 instruction): F-01 and F-02 only.**
Findings F-03 … F-16 were **not** silently changed in this phase. One note for
honesty: a previous remediation pass in this same working tree (before this
instruction) already fixed F-03, F-04, F-05, F-06, F-07, F-08 (code side), F-10,
F-12 and F-13 — those are documented separately in
`SECURITY_REMEDIATION_REPORT.md`. This phase **hardened F-02 further** (atomic
reward, concurrency guard, one-time claim) and re-verified F-01 end-to-end.

- Date: 2026-12-18 (local, GMT+7)
- Target: local repository only — `backend/` (FastAPI + SQLAlchemy) against the
  **isolated throw-away test SQLite database** (`tests/conftest.py`). No live
  server, no production data, no third-party service was attacked.
- Baseline report (historical record, not overwritten): `SECURITY_AUDIT_REPORT.md`.
- Verdicts: **F-01 FIXED · RETESTED — PASS**; **F-02 FIXED · RETESTED — PASS**.

---

## 1. F-01 — Google OAuth redirect → handoff-ticket takeover

### 1.1 Root cause

`backend/app/api/google.py` accepted a redirect destination from the request
itself:

```python
# HEAD (vulnerable) — google.py
def _origin_of(request):
    candidate = request.headers.get("origin")           # attacker supplied
    if not candidate:
        candidate = request.headers.get("referer")      # attacker supplied
    ...
def _pack_state(state, next_path, origin):              # origin stored in cookie
    json.dumps({"s": state, "n": next_path, "o": origin or ""})
def _frontend(path, origin=None):
    base = (origin or settings.frontend_url).rstrip("/")
    return f"{base}{path}"
```

A request with `Origin: https://evil.example` (or a `Referer` on that origin)
made the OAuth callback redirect the **one-time handoff ticket** to
`https://evil.example/login?ticket=…`. Whoever holds that ticket can exchange it
for a session for the victim's account.

### 1.2 Exact security changes

File: `backend/app/api/google.py`

- **Removed** `_origin_of()`, `_stored_origin()` and the `origin` parameter from
  every code path (`google_start`, `google_callback`, `_fail`, `_frontend`).
- `_pack_state(state, next_path)` / `_unpack_state()` carry only `{s, n}`.
  A legacy state cookie that still contains `o` is simply ignored.
- `_frontend(path)` now always resolves against `settings.frontend_url` — a
  configuration value (`SPT_FRONTEND_URL`), never a request header.
- Preserved unchanged: HMAC-signed state cookie + constant-time comparison
  (`test_callback_rejects_forged_state`), the one-time handoff ticket (burned on
  exchange / expires) and the `safe_next` path sanitizer (never leaves the site).
- Added an IP rate limit on `google_start` (`gstart:<client_ip>`, 20/60 s).

Related files (limiter key only, shared with F-08):
`backend/app/core/deps.py` (new `client_ip()`), `backend/app/core/config.py`
(new `trust_proxy_headers`, env `SPT_TRUST_PROXY_HEADERS`), `backend/app/api/auth.py`,
`backend/app/api/desk.py`.

### 1.3 Regression tests (all in `backend/tests/test_google_auth.py`, 17 pass)

| Test | What it pins |
|---|---|
| `test_start_never_redirects_to_a_request_header_origin` | `start` with `Origin: https://evil.example` / evil `Referer` never redirects or stores that origin |
| `test_callback_ignores_origin_headers_and_stored_origin` | callback with evil `Origin`/`Referer` **and** a forged legacy state cookie containing `o=evil` still redirects only to `frontend_url` |
| `test_legacy_state_cookie_with_origin_field_is_ignored` | old `o` field is ignored |
| `test_full_callback_round_trip_issues_a_handoff` | legitimate flow still completes (ticket issued at the correct origin) |
| `test_exchange_burns_the_ticket` / `test_exchange_refuses_expired_ticket` | one-time ticket preserved |
| `test_callback_rejects_forged_state` / `test_safe_next_never_leaves_the_site` | state + return-path controls preserved |
| `tests/test_security_fixes.py::test_f01_google_redirect_ignores_request_origin` | unconfigured bounce stays on `frontend_url`; configured start goes to `accounts.google.com` with **no origin in the cookie** |

### 1.4 Original exploit → retest

- **Before**: the old tests `test_start_returns_to_the_origin_that_opened_it`
  and `test_callback_returns_to_the_origin_stored_with_the_state` (HEAD
  `backend/tests/test_google_auth.py` lines 214/228) *asserted the vulnerable
  behaviour*: the redirect base equalled the `Origin` header. That was the
  exploit written down as a feature.
- **After**: those tests were removed and replaced by the three malicious-origin
  tests above. Retest result: `17 passed in 1.30s`.

---

## 2. F-02 — Referral self-increment → Premium privilege escalation

### 2.1 Root cause

`POST /api/v1/promo/referral` worked on the **caller's own** referral record:

```python
# HEAD (vulnerable) — account.py
@router.post("/promo/referral")
def referral_signup(user: CurrentUser, db: DB):
    ref = db.scalar(select(Referral).where(Referral.user_id == user.id))
    ref.signups += 1
    if ref.signups >= 30 and user.plan in ("free", "pro"):
        user.plan = "vip"            # → premium
        rewarded = True
```

Any Free account could send 30 requests to itself and become Premium:

```bash
for i in $(seq 30); do curl -b cookie -X POST .../api/v1/promo/referral; done
```

No referrer code was needed, no distinct referred account was required, and
there was no concurrency control.

### 2.2 Exact security changes

Files: `backend/app/api/account.py`, `backend/app/schemas.py`,
`backend/app/models.py`, `backend/app/core/db.py`.

1. **New `ReferralSignup` table** (`referral_signups`) with
   `UniqueConstraint("referral_id", "user_id")` — one signup per referred
   account, enforced by the database.
2. **New `Referral.rewarded_at` column** (nullable epoch ms) — the one-time
   reward marker. Added to `_ADDED_COLUMNS` in `app/core/db.py` so existing
   SQLite/Postgres databases get the column on boot (`ALTER TABLE referrals ADD
   COLUMN rewarded_at INTEGER`; `BIGINT` on PostgreSQL). No destructive migration.
3. **`ReferralIn.code`** is now required by the endpoint body; `event`/other
   fields are ignored (`schemas.py`).
4. **Eligibility checks (server-side):**
   - missing code → `400 bad_request`;
   - unknown code → `404 not_found`;
   - referring yourself → `400 "You cannot refer yourself."`.
5. **Count once per referred account, concurrency-safe:**
   - the insert runs inside a `SAVEPOINT` (`db.begin_nested()`); a concurrent
     request that loses the unique constraint raises `IntegrityError`, which is
     caught and treated as "already counted" (no 500, no double count);
   - the counter is incremented **in SQL** (`UPDATE referrals SET signups =
     signups + 1`), not read-modify-write in Python;
   - the signup rows are the source of truth: `signups` in the response (and
     the reward gate) is `COUNT(*)` of the rows; the stored counter self-heals
     to match.
6. **Reward goes to the referrer, never the caller, and only once:**
   - gate: `signups >= 30` **and** `referrals.rewarded_at IS NULL` **and**
     referrer plan is not already `premium`;
   - claimed with a guarded `UPDATE referrals SET rewarded_at = ? WHERE id = ?
     AND rewarded_at IS NULL`; only the request that wins the `rowcount` sets
     `referrer.plan = "premium"`. A later downgrade of the referrer cannot let
     the same code pay again.
   - Legacy plan name `"vip"` is gone; the reward sets `"premium"` (matching
     `PLAN_ORDER` / `normalise_plan`).

### 2.3 Regression tests (`backend/tests/test_security_fixes.py`, 5 F-02 tests)

| Test | What it pins |
|---|---|
| `test_f02_referral_cannot_be_self_incremented` | the original 30-call self-attack returns `400` every time; caller stays Free |
| `test_f02_referral_counts_once_per_referred_account` | same account signing up twice counts 1 |
| `test_f02_reward_goes_to_the_referrer_not_the_caller` | 29 real distinct signup rows + 1 → referrer becomes `premium`, referred account stays `free` |
| `test_f02_reward_cannot_be_claimed_twice` | after the reward is paid the referrer is downgraded to free; a 31st distinct signup counts (`signups == 31`) but `rewarded is False` and nobody is promoted |
| `test_f02_concurrent_signups_count_once` | **6 parallel POSTs** from the same account → all 200, `max(signups) == 1`, final `GET /promo` shows 1 |

Run: `pytest tests/test_security_fixes.py -k f02 -v` → **5 passed**.

### 2.4 Original exploit → retest

- **Before** (HEAD `backend/app/api/account.py`, quoted above): 30 anonymous
  self-calls set `user.plan="vip"`. Reproduced from source; old code had no body
  and no code parameter at all.
- **After**: same 30 calls (with the caller's own code) now return `400` each
  and the account stays `free` — asserted by
  `test_f02_referral_cannot_be_self_incremented`.

### 2.5 Residual risk (documented, NOT silently accepted as fixed)

The threshold (30 counted signups) still relies on 30 *distinct accounts*. With
no email verification (F-09, open) an attacker with time can register 30
throwaway accounts and pay a referrer Premium. Recommended next step (needs
product approval): require a verified e-mail or a first paid/real activity
before a signup counts, or route the reward through staff confirmation.
This is tracked under **F-09** in `SECURITY_REMEDIATION_REPORT.md`.

---

## 3. Test evidence summary

| Run | Result |
|---|---|
| `pytest tests/test_google_auth.py -v` | **17 passed** |
| `pytest tests/test_security_fixes.py -k "f01 or f02" -v` | **6 passed** (1 F-01 + 5 F-02 incl. concurrency) |
| `pytest tests/test_security_fixes.py -k f02 -v` | **5 passed** |
| `pytest tests/test_security_probes.py -q` | **13 passed** (broader IDOR / BFLA / mass-assignment / SQLi / cookie / CORS probes — see `SECURITY_TEST_COVERAGE.md`) |
| Full backend suite `pytest -o addopts=""` | **1219 passed · 0 failed** (94.7 s) — run including this phase's tests |
| `ruff check` on every file changed in this phase | clean |

## 4. Manual deployment / migration requirements

1. Restart the backend; `init_db()` will add `referrals.rewarded_at` to the
   existing database automatically (no manual SQL, no data loss).
2. No environment variable is required for F-01/F-02 themselves. (F-08's
   `SPT_TRUST_PROXY_HEADERS=1` is a separate deployment action — see
   `SECURITY_REMEDIATION_REPORT.md` §7.)
3. Frontend: the referral form must send `{"code": "<referrer code>"}` to
   `POST /api/v1/promo/referral`; the endpoint now rejects a body without a
   code. (`homepage/src/app/(app)/subscription/page.tsx` should be checked in
   the next frontend pass — no frontend build was made in this backend phase.)

## 5. Prioritized plan for the remaining findings (do not bundle into one change)

| Priority | Finding | Status before next phase | Work |
|---|---|---|---|
| P1 | F-09 e-mail verification + Google auto-link | **Open** | Verified e-mail before reward/paid entitlements; refuse Google link-by-email for unverified password accounts |
| P1 | F-08 prod proxy config | Code done, **deploy action** | Set `SPT_TRUST_PROXY_HEADERS=1` on Render; verify limits are per client |
| P2 | F-16 atomic quota (check-then-act in `charge_credits`) | Open | Single conditional UPDATE / row lock; re-run concurrency test |
| P2 | F-11 state-changing GETs | Open | Convert `GET /promo`, annotation explain, learning-memory refresh, signal sweep to POST (or make side-effect-free) |
| P2 | F-14 CSP + hide `/docs` in prod + generic job errors + security headers on API | Open | Next.js CSP with nonce (needs `THEME_SCRIPT`/`STRIP_EXTENSION_ATTRS` review); `docs_url=None` when `SPT_ENV=prod`; API response headers middleware |
| P3 | F-15 dependencies | Open | Pin `requirements.txt`/lockfile, `pip-audit` (4 `orjson` advisories via `pysignalr`, no fixed version yet), zod 3→4 (breaking) needs approval; add audit to CI |
| P3 | Hardening | New | `xml.etree.ElementTree.fromstring` on RSS XML → `defusedxml` or `feedparser`; `hashlib.sha1(..., usedforsecurity=False)` to silence bandit B324 cache-key false positives; SSE `/markets/stream` anonymous concurrency limits |
