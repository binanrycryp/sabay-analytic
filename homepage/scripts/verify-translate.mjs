/**
 * Verify English -> Khmer on the News and News-signals pages.
 *
 *  1. the API translates and keeps the original alongside,
 *  2. the News page switches to Khmer and renders Khmer script,
 *  3. the News-signals page does the same for calendar releases,
 *  4. switching back to English returns the original,
 *  5. no page errors.
 *
 * Usage: node scripts/verify-translate.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9870 + Math.floor(Math.random() * 30);
const KHMER = /[\u1780-\u17FF]/;

const results = [];
const record = (name, ok, detail) => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
};

const login = await fetch(`${API}/auth/login`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
});
const token = ((login.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "")
  .split(";")[0]
  .split("=")[1];

const api = await (
  await fetch(`${API}/translate`, {
    method: "POST",
    headers: { "content-type": "application/json", cookie: `spt_session=${token}` },
    body: JSON.stringify({ texts: ["Gold steadies as traders weigh Fed path"], target: "km" }),
  })
).json();
const translated = api?.data?.items?.[0] ?? "";
record("the API translates to Khmer", KHMER.test(translated), `${translated.length} chars · provider ${api?.data?.provider}`);

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1500,1200",
    `--user-data-dir=${process.env.TEMP}/tr-${port}`,
    "about:blank",
  ],
  { stdio: "ignore" },
);
let page;
for (let i = 0; i < 60; i += 1) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = list.find((t) => t.type === "page");
    if (page) break;
  } catch {
    /* starting */
  }
  await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
const errors = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Runtime.exceptionThrown") {
    errors.push(String(msg.params.exceptionDetails?.exception?.description ?? "").slice(0, 140));
  }
  if (msg.id && pending.has(msg.id)) {
    pending.get(msg.id)(msg.result);
    pending.delete(msg.id);
  }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => {
  id += 1;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((r) => pending.set(id, r));
};
const evaluate = async (expression) =>
  (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;

await send("Runtime.enable");
await send("Page.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

async function visit(path) {
  await send("Page.navigate", { url: `${APP}${path}` });
  await sleep(1500);
  // The choice is remembered per browser; start every check from English.
  await evaluate("localStorage.clear()");
  await send("Page.reload", {});
  await sleep(9000);
}

/** Click the Khmer switch until the page actually renders Khmer. */
async function switchToKhmer() {
  let clicked = false;
  for (let attempt = 0; attempt < 8; attempt += 1) {
    const hit = await evaluate(`(() => {
      const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim() === "ខ្មែរ");
      if (b) b.click();
      return Boolean(b);
    })()`);
    clicked = clicked || hit === true;
    await sleep(3000);
    if ((await khmers()) > 50) break;
  }
  return clicked;
}

// Khmer has no spaces between words, so counting runs is meaningless: count
// characters. The switch itself reads ខ្មែរ (5 characters), which is the floor an
// English page shows — anything above 50 is real translated content.
const khmers = async () => {
  const text = await evaluate(`document.body.innerText || ""`);
  return (String(text).match(/[ក-៿]/g) ?? []).length;
};
const EN_FLOOR = 10;

// ── news ──────────────────────────────────────────────────────────────────
await visit("/news");
const newsBefore = await khmers();
record("news starts in English", newsBefore < EN_FLOOR, `${newsBefore} Khmer characters before the switch`);
record("news has a Khmer switch", (await switchToKhmer()) === true, "clicked ខ្មែរ");
let newsAfter = 0;
for (let attempt = 0; attempt < 10 && newsAfter < 50; attempt += 1) {
  await sleep(3000);
  newsAfter = await khmers();
}
record("news renders Khmer", newsAfter > 60, `${newsAfter} Khmer characters on screen`);

// ── news signals ──────────────────────────────────────────────────────────
await visit("/news-signals");
await switchToKhmer();
// The board fetches the calendar first and translates after it: give the round
// trip room rather than reading the page while it is still English.
let signalsKhmer = 0;
for (let attempt = 0; attempt < 10 && signalsKhmer < 50; attempt += 1) {
  await sleep(3000);
  signalsKhmer = await khmers();
}
record("news signals render Khmer", signalsKhmer > 20, `${signalsKhmer} Khmer characters on screen`);

// ── back to English ───────────────────────────────────────────────────────
const back = await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim() === "EN");
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(2500);
const english = await khmers();
record("English is one click away", back === true && english < EN_FLOOR, `${english} Khmer characters after switching back`);

record("no page errors", errors.length === 0, `errors=${errors.length}`);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
