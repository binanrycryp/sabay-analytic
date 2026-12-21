# Deploy for free — Neon + Render + Vercel

Three free pieces, no credit card for any of them:

| Piece | Host | Free plan (checked Dec 2026) | Notes |
|---|---|---|---|
| Database | **Neon** (already live) | Free plan, project `sabay-analytics`, branch `main` | nothing to do — the URL is the one in `backend/.env` |
| Desk API (`backend/`) | **Render** — free web service | 512 MB / 0.1 CPU, 750 instance-hours a month, sleeps after 15 idle minutes (≈1 min wake) | `render.yaml` in the repo root is the whole config |
| Web app (`homepage/`) | **Vercel** — Hobby plan | $0, no card; Next.js 16 deploys as-is | Hobby is for personal / non-commercial use only |

Why these two: Render is the only free host that runs a **long-lived Python process**
without a card (the desk has background loops and a WebSocket feed; serverless
Python like Vercel Functions would break them). Vercel is the zero-config home
for Next.js; if the site ever becomes commercial, Netlify Free (300 credits) is
the same repo with a different host.

> The two steps below need your GitHub sign-in in a browser — accounts cannot be
> created from the terminal. Everything else is prepared: after each step, tell
> me and I'll verify the live URLs and finish the wiring.

## 1. Backend → Render (Blueprint)

1. Open <https://dashboard.render.com>, sign in with GitHub (email verification,
   no card for the free plan).
2. **New → Blueprint**, connect the repo **`chhengmengsithy-blip/Sabay-analytic`**.
   Render reads `render.yaml` and shows one service: `sabay-desk-api`
   (free plan, region Singapore, `rootDir: backend`).
3. It asks for **`SPT_DATABASE_URL`** — paste the Neon `main` string. Take it from
   this machine (`backend/.env`, the `SPT_DATABASE_URL=` line) or Neon dashboard →
   Connect → **key must start with `postgresql+psycopg://`** (not plain
   `postgresql://`; append `?sslmode=require` if missing).
4. **Apply**. First build takes a few minutes (pip install), then boot ~40 s
   (schema check + seed + market feed warm-up).
5. Your API is now at `https://sabay-desk-api.onrender.com`.
   Smoke test:
   ```bash
   curl -s https://sabay-desk-api.onrender.com/api/v1/health
   # expect: {"ok":true,"data":{"status":"ok",...,"database":"external",...}}
   ```

## 2. Frontend → Vercel

1. Open <https://vercel.com>, **Continue with GitHub** (Hobby plan, no card).
2. **Add New → Project → Import** `chhengmengsithy-blip/Sabay-analytic`.
3. Set **Root Directory → `homepage`** (Edit next to "Root Directory").
   Framework preset: Next.js (auto-detected).
4. Under **Environment Variables**, add one variable:
   `SPT_API_URL = https://sabay-desk-api.onrender.com`
   (this is read by `next.config.mjs` at build time to wire the `/api/desk/*` proxy).
5. **Deploy**. The site is now at `https://<project>.vercel.app`.
   Smoke test:
   ```bash
   curl -s https://<project>.vercel.app/api/desk/health
   # goes through the Next proxy → the same JSON as above
   ```

## 3. Wire them together (one minute, in Render)

Render → `sabay-desk-api` → **Environment** → add:

| Key | Value |
|---|---|
| `SPT_FRONTEND_URL` | `https://<project>.vercel.app` |
| `SPT_CORS_ORIGINS` | `https://<project>.vercel.app` |

Save — Render redeploys by itself. (The browser talks to the API only through the
Vercel proxy, so CORS is a belt-and-braces value; `SPT_FRONTEND_URL` is what Google
sign-in redirects back to.)

Optional, same screen:
- `LLM_GOOGLE_API_KEY`, `LLM_GROQ_API_KEY`, `LLM_NVIDIA_API_KEY`, … — the desk runs
  without any key (rule engine fallback); add one or more for the LLM panel.
- `SPT_GOOGLE_CLIENT_ID` / `SPT_GOOGLE_CLIENT_SECRET` — Google sign-in; then put the
  redirect URI `https://<project>.vercel.app/api/desk/auth/google/callback` in the
  Google Cloud console.

## 4. Keep the free instance awake (optional, one field)

Render sleeps after 15 minutes without traffic. While asleep the background loops
(alerts, broadcast, market stream) stop and the next visit waits about a minute.
`.github/workflows/keepalive.yml` pings `/health` every 10 minutes to keep it up,
inside the 750 free instance-hours a month (744 hours in a 31-day month).

GitHub → repo → **Settings → Secrets and variables → Actions → Variables → New
variable**:

```
SPT_PUBLIC_API_URL = https://sabay-desk-api.onrender.com
```

Until that variable exists the workflow is a no-op.

## What the deployment runs on

- **Data:** the same Neon database as local (`main` branch of `sabay-analytics`) —
  the demo account `demo@desk.local / demo1234` and all cards/signals are already in it.
- **Market data:** the backend's providers are key-free (Biquote, Binance, Yahoo),
  so prices work on the deployed API without extra config.
- **Env vars** that matter on Render: `SPT_DATABASE_URL` (required), `SPT_ENV=prod`,
  `SPT_COOKIE_SECURE=1` (already in `render.yaml`), `SPT_FRONTEND_URL`.
- **`SPT_ENV=prod` secures billing:** the demo payment confirmation
  (`POST /api/v1/billing/confirm`) is refused in prod — only a verified gateway
  callback may mark a subscription paid. In dev/test the demo flow still works.
  If you deploy without a payment gateway, users cannot self-upgrade (that is the
  point).
- **Referrals** count one signup per referred account against the referrer's code
  (`POST /api/v1/promo/referral {"code": "…"}`); the old self-increment is gone.
  The referral code is created at registration (`POST /api/v1/promo/code` covers older
  accounts); `GET /api/v1/promo` is read-only.
- **E-mail verification (F-09):** password registrations start unverified. Set
  `SPT_SMTP_HOST`, `SPT_SMTP_PORT`, `SPT_SMTP_USERNAME`, `SPT_SMTP_PASSWORD`,
  `SPT_SMTP_FROM` so `POST /api/v1/auth/verify/send`, password reset
  (`/auth/password/forgot`), e-mail 2FA (`/auth/2fa/send`) and the 3-day plan-expiry
  reminder can mail codes/messages. Without
  SMTP the endpoint reports `delivery: "not_configured"` and staff can still mark an
  account verified from the admin console (`PATCH /api/v1/admin/users/{id}` with
  `{"email_verified": true}`). Unverified accounts can sign in and pay, but cannot
  start the trial or count as a referral signup, and Google sign-in will not
  auto-link to an unverified password account (the owner signs in with the password
  first, then connects Google from the Profile page — `GET /api/v1/auth/google/start?link=1`).
- **Behind the Vercel proxy:** set `SPT_TRUST_PROXY_HEADERS=1` on Render so rate
  limits key on the real client address instead of the proxy IP. The start command
  in `render.yaml` passes `--no-proxy-headers` so uvicorn never rewrites
  `request.client` from `X-Forwarded-For` on its own; client-IP trust is decided
  only by that setting (`app/core/deps.py::client_ip`, last XFF entry). Without
  `--no-proxy-headers` any caller uvicorn treats as a local proxy can bypass the
  IP rate limit by rotating `X-Forwarded-For` (measured in the brute-force pass).
  On go-live, confirm once that Render's edge overwrites/appends the real client
  address as the last XFF entry.
- **Optional free bot check (Cloudflare Turnstile):** set `SPT_TURNSTILE_SITE_KEY`
  and `SPT_TURNSTILE_SECRET` on Render (both needed to switch it on; leave empty to
  keep the honeypot + rate limits only). Create a free Turnstile widget at
  Cloudflare with the production domain and `localhost` as hostnames. Only the
  backend needs these env vars — the login page reads the public site key from
  `GET /api/v1/auth/turnstile`. The CSP already allows
  `challenges.cloudflare.com` for the widget script and iframe.
- **API docs are off in prod:** `SPT_ENV=prod` disables `/docs`, `/redoc`,
  `/openapi.json` and the `/api/v1/` route index. The web app sends a strict
  nonce-based Content-Security-Policy from `homepage/src/proxy.ts`.
- **Demo account on the live site (F-17):** the boot seed is OFF in production
  and a `demo@desk.local` still using the README password `demo1234` has its
  login locked on the next boot. If you want a demo login on the live site, set
  `SPT_DEMO_PASSWORD` to a private value (the account uses that password instead).
  Local dev still seeds `demo@desk.local / demo1234` as documented in the README.
- **Never commit** `SPT_DATABASE_URL` or any LLM key — they go only into the Render
  dashboard (the `sync: false` marker in `render.yaml` asks for values without
  storing them in git).

## Free-tier facts to know

- Render free: 750 instance-hours/month per workspace; a month has at most 744 hours,
  so one always-awake service fits. Render labels free instances "not for production"
  — fine for a live demo. No persistent disk: the backend already keeps its state in
  Neon and re-fetches the small JSON caches on boot.
- Vercel Hobby: personal, non-commercial; 100 GB transfer, 1M function invocations.
  At the limit, usage pauses rather than bills.
- Neon free: project `sabay-analytics` scales compute to zero when idle; the first
  request after a quiet spell waits a fraction of a second.

## If something fails

| Symptom | Fix |
|---|---|
| Render build fails on `psycopg` | check `requirements.txt` still has `psycopg[binary]`; Python version comes from `PYTHON_VERSION` in `render.yaml` |
| `/api/v1/health` answers 500 and the log says `OperationalError` | `SPT_DATABASE_URL` on Render is missing `+psycopg`, has the wrong password, or points at a paused Neon branch |
| Site loads but prices/login fail with 502 | `SPT_API_URL` on Vercel is blank or still `http://127.0.0.1:8000`; set it and **redeploy** (it is read at build time) |
| First visit hangs for a minute | Render cold start — enable the keepalive in step 4 |
| Sign-in succeeds but refreshes kick you out | `SPT_COOKIE_SECURE=1` requires HTTPS — use the `.vercel.app` URL, not a plain-HTTP host |
