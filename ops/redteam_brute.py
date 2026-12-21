"""Controlled brute-force test harness (authorized, local isolated instance).

Starts a throw-away SABAY Analytics backend (own SQLite file, port 8011,
SPT_ENV=dev so the real rate limiter is active), seeds throw-away accounts
directly into that isolated database, then runs real brute-force attempts over
HTTP and reports what an attacker actually gets:

  phase 0  login timing: existing e-mail vs unknown e-mail (enumeration probe)
  phase 1  verification code: wrong codes until the attempt lock (separate buckets)
  phase 2  password brute force against a legacy weak password + a strong one
  phase 3  password spraying (1 guess across many accounts) - after a window reset
  phase 4  X-Forwarded-For rotation - does spoofing bypass the limiter?
  phase 5  session-token guessing against GET /me (no limiter needed)

Nothing here touches the real dev database or any public host: the database is
a temp file deleted at the end and the server listens on 127.0.0.1 only.

Run:  backend/.venv/Scripts/python.exe ops/redteam_brute.py
"""

from __future__ import annotations

import json
import os
import pathlib
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PORT = 8011
BASE = f"http://127.0.0.1:{PORT}/api/v1"
TEMP_DB = BACKEND / "data" / f"redteam-brute-{uuid.uuid4().hex[:8]}.db"

# Real-world common passwords (the kind a dictionary attack tries first).
COMMON_WORDS = [
    "123456", "password", "12345678", "qwerty", "123456789", "letmein1", "12345",
    "1234", "111111", "1234567", "dragon", "123123", "baseball", "abc123", "football",
    "monkey", "shadow", "master", "666666", "qwertyuiop", "123321",
    "mustang", "1234567890", "michael", "654321", "pussy", "superman", "1qaz2wsx",
    "7777777", "fuckyou", "121212", "000000", "qazwsx", "123qwe", "killer",
    "trustno1", "jordan", "jennifer", "zxcvbnm", "asdfgh", "hunter", "buster",
    "soccer", "harley", "batman", "andrew", "tigger", "sunshine", "iloveyou", "2000",
]

STRONG_PASSWORD = "Tr0ub4dor&3xK9-legacy"


def env_for_child() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "SPT_ENV": "dev",  # rate limiter active (it is skipped only in "test")
            "SPT_DATABASE_URL": f"sqlite:///{TEMP_DB.as_posix()}",
            "SPT_SEED_DEMO": "0",  # fast boot: no demo seed
            "SPT_TRUST_PROXY_HEADERS": "0",  # default: XFF is not trusted
            "PYTHONPATH": str(BACKEND),
        }
    )
    return env


def http(method: str, path: str, body: dict | None = None, headers: dict | None = None, cookie: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, method=method)
    req.add_header("content-type", "application/json")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    if cookie:
        req.add_header("cookie", cookie)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = resp.read()
            status = resp.status
            resp_headers = dict(resp.headers.items())
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
        resp_headers = dict(exc.headers.items())
    elapsed = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(payload)
    except Exception:
        parsed = None
    return status, parsed, resp_headers, elapsed


def wait_health(timeout: float = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status, _, _, _ = http("GET", "/health")
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(1.0)
    raise SystemExit("isolated backend did not come up")


def seed_accounts(emails: dict[str, str]) -> None:
    """Insert the test users straight into the isolated DB (no register limiter)."""
    sys.path.insert(0, str(BACKEND))
    from app.core.db import SessionLocal, init_db  # noqa: PLC0415
    from app.core.security import hash_password, new_id  # noqa: PLC0415
    from app.core.timeutil import day_key, now_ms  # noqa: PLC0415
    from app.models import UsageDaily, User, UserSettings  # noqa: PLC0415

    init_db()
    db = SessionLocal()
    try:
        now = now_ms()
        for email, password in emails.items():
            user = User(
                id=new_id("usr"),
                email=email,
                name="RedTeam",
                password_hash=hash_password(password),
                plan="free",
                email_verified=email.endswith("@verified.test"),
                created_at=now,
            )
            db.add(user)
            db.flush()
            db.add(UserSettings(user_id=user.id, updated_at=now))
            db.add(UsageDaily(user_id=user.id, day=day_key(now)))
        db.commit()
    finally:
        db.close()


def print_result(marker: str, detail: str) -> None:
    print(f"[{marker}] {detail}", flush=True)


def main() -> int:
    if TEMP_DB.exists():
        TEMP_DB.unlink()
    TEMP_DB.parent.mkdir(parents=True, exist_ok=True)

    env = env_for_child()
    # Seed after the server is up so the DB exists; env vars are already set here
    # because seed_accounts imports app modules in this process.
    os.environ.update({k: env[k] for k in ("SPT_ENV", "SPT_DATABASE_URL", "SPT_SEED_DEMO", "SPT_TRUST_PROXY_HEADERS")})

    print(f"isolated instance: {TEMP_DB.name} on 127.0.0.1:{PORT} (SPT_ENV=dev, limiter active)")
    server = subprocess.Popen(
        [
            str(BACKEND / ".venv" / "Scripts" / "python.exe"),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--no-proxy-headers",
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    report: dict[str, object] = {}
    try:
        wait_health()

        weak_email = f"legacy-weak-{uuid.uuid4().hex[:6]}@verified.test"
        strong_email = f"strong-user-{uuid.uuid4().hex[:6]}@verified.test"
        unverified_email = f"code-brute-{uuid.uuid4().hex[:6]}@desk.test"
        spray_emails = [f"spray-{i}-{uuid.uuid4().hex[:5]}@verified.test" for i in range(24)]
        accounts = {weak_email: "letmein1", strong_email: STRONG_PASSWORD, unverified_email: STRONG_PASSWORD}
        for email in spray_emails:
            accounts[email] = STRONG_PASSWORD
        seed_accounts(accounts)
        print(f"seeded {len(accounts)} isolated test accounts (weak legacy, strong, unverified, 24 spray targets)")

        # ── Phase 0: login timing - existing e-mail vs unknown ───────────────
        existing_times: list[float] = []
        unknown_times: list[float] = []
        for i in range(6):
            _, _, _, ms = http("POST", "/auth/login", {"email": strong_email, "password": f"wrong-guess-{i}"})
            existing_times.append(ms)
        for i in range(6):
            _, _, _, ms = http(
                "POST", "/auth/login", {"email": f"ghost-{uuid.uuid4().hex[:6]}@nowhere.test", "password": "x12345678"}
            )
            unknown_times.append(ms)
        timing = {
            "existing_median_ms": round(statistics.median(existing_times), 1),
            "unknown_median_ms": round(statistics.median(unknown_times), 1),
            "ratio": round(statistics.median(existing_times) / max(0.01, statistics.median(unknown_times)), 1),
        }
        report["timing_enumeration"] = timing
        print_result(
            "timing",
            f"existing e-mail median {timing['existing_median_ms']} ms vs unknown {timing['unknown_median_ms']} ms "
            f"(x{timing['ratio']}) - measurable username enumeration {('FINDING' if timing['ratio'] > 3 else 'not observed')}",
        )

        # ── Phase 1: verification-code brute force ──────────────────────────
        status, body, headers, _ = http("POST", "/auth/login", {"email": unverified_email, "password": STRONG_PASSWORD})
        cookie = None
        for key, value in headers.items():
            if key.lower() == "set-cookie" and value.startswith("spt_session="):
                cookie = value.split(";")[0]
        if status != 200 or not cookie:
            print_result("verify-code", f"could not log in the unverified account: {status}")
        else:
            http("POST", "/auth/verify/send", cookie=cookie)
            code_results = []
            for guess in range(8):
                code = f"{guess:06d}"
                st, parsed, _, _ = http("POST", "/auth/verify/confirm", {"code": code}, cookie=cookie)
                code_results.append(st)
            report["verify_code_bruteforce"] = code_results
            print_result("verify-code", f"8 wrong codes -> statuses {code_results} (lock expected: 400 x5 then 429)")

        # ── Phase 2: dictionary attack on weak vs strong password ───────────
        # Window budget after phase 0: 13/20 IP used; per-email strong 6/10.
        time.sleep(61)  # let the 1-minute windows reset for a clean run
        weak_attempts = 0
        weak_found = False
        for word in COMMON_WORDS[:12]:
            weak_attempts += 1
            st, _, _, _ = http("POST", "/auth/login", {"email": weak_email, "password": word})
            if st == 200:
                weak_found = True
                break
            if st == 429:
                weak_found = False
                break
        print_result(
            "brute-weak",
            f"legacy weak password 'letmein1' guessed in {weak_attempts} attempt(s) - "
            f"{'SUCCESS before lockout (weak password falls in the first 10 guesses)' if weak_found else 'not found / blocked'}",
        )

        strong_results = []
        for i in range(12):
            st, _, _, _ = http("POST", "/auth/login", {"email": strong_email, "password": COMMON_WORDS[i % len(COMMON_WORDS)]})
            strong_results.append(st)
        report["weak_password"] = {"attempts": weak_attempts, "guessed": weak_found}
        report["strong_password"] = strong_results
        print_result(
            "brute-strong",
            f"12 dictionary guesses on strong password -> statuses {strong_results} "
            "(expect 10x401 then 429: per-e-mail throttle)",
        )

        # ── Phase 3: password spraying across 24 accounts (1 guess each) ────
        time.sleep(61)
        spray_results = []
        for email in spray_emails[:24]:
            st, _, _, _ = http("POST", "/auth/login", {"email": email, "password": "Password123!"})
            spray_results.append(st)
        report["password_spray"] = spray_results
        blocked_at = next((i + 1 for i, st in enumerate(spray_results) if st == 429), None)
        print_result(
            "spray",
            f"24 accounts x 1 guess -> 429 first seen at attempt {blocked_at} "
            f"(per-IP limiter: {sum(1 for s in spray_results if s == 401)} processed)",
        )

        # ── Phase 4: X-Forwarded-For rotation ───────────────────────────────
        time.sleep(61)
        xff_results = []
        for i, email in enumerate(spray_emails[:22]):
            spoofed = f"203.0.113.{i + 1}"
            st, _, _, _ = http(
                "POST",
                "/auth/login",
                {"email": email, "password": "Password123!"},
                headers={"X-Forwarded-For": spoofed, "X-Real-IP": spoofed},
            )
            xff_results.append(st)
        report["xff_rotation"] = xff_results
        xff_blocked = next((i + 1 for i, st in enumerate(xff_results) if st == 429), None)
        print_result(
            "xff-spoof",
            f"22 rotated fake X-Forwarded-For addresses -> 429 first seen at attempt {xff_blocked} "
            "(limiter keys on the real socket IP: uvicorn --no-proxy-headers, SPT_TRUST_PROXY_HEADERS=0)",
        )

        # ── Phase 5: session-token guessing ─────────────────────────────────
        token_results = []
        for _ in range(100):
            token = uuid.uuid4().hex + uuid.uuid4().hex
            st, _, _, _ = http("GET", "/me", headers={"authorization": f"Bearer {token}", "cookie": f"spt_session={token}"})
            token_results.append(st)
        report["token_guessing"] = {"attempts": 100, "successes": sum(1 for s in token_results if s == 200)}
        print_result(
            "token-brute",
            f"100 random 256-bit tokens -> {sum(1 for s in token_results if s == 200)} valid sessions",
        )

        # ── Reset check: after a window the limiter lets a legitimate login in
        time.sleep(61)
        st, _, _, _ = http("POST", "/auth/login", {"email": strong_email, "password": STRONG_PASSWORD})
        report["window_reset_login"] = st
        print_result("window-reset", f"legitimate login after 61 s window -> {st} (200 = window resets correctly)")

        print("\nJSON:")
        print(json.dumps(report, indent=2))
        return 0
    finally:
        server.terminate()
        try:
            server.wait(timeout=8)
        except Exception:
            server.kill()
        if os.name == "nt":
            # uvicorn may have spawned a child on Windows; kill the whole tree so
            # the port is released and the temp DB can be deleted.
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(server.pid)], capture_output=True, check=False)
        time.sleep(1.0)
        try:
            TEMP_DB.unlink(missing_ok=True)
            for suffix in ("-wal", "-shm"):
                pathlib.Path(str(TEMP_DB) + suffix).unlink(missing_ok=True)
        except Exception:
            pass
        print("isolated server stopped, temp database removed")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    raise SystemExit(main())
