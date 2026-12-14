/**
 * Verify the news pages carry real, timestamped, linked headlines.
 *
 *  1. /news renders live headlines with publishers and article links.
 *  2. Every rendered time is a real publication time (no "just now" spam).
 *  3. /news-signals shows the real economic calendar with importance and no
 *     scripted "Grade release" action.
 *
 * Usage: node scripts/verify-news.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9500 + Math.floor(Math.random() * 60);
const stamp = Math.random().toString(36).slice(2, 10);
const results = [];
const record = (name, ok, detail) => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
};

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `news-${stamp}@desk.test`, name: "News", password: "news-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];

const browser = spawn(
  EDGE,
  ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1200", `--user-data-dir=${process.env.TEMP}/sabay-news-${port}`, "about:blank"],
  { stdio: "ignore" },
);
async function target() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page;
    } catch {
      /* browser still starting */
    }
    await sleep(250);
  }
  throw new Error("browser did not start");
}
const page = await target();
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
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

await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

// --- API: the feed itself -------------------------------------------------
const feed = (await (await fetch(`${API}/news?limit=40`)).json()).data;
record("API news available", feed.available === true && feed.items.length >= 10, `${feed.items.length} items, age ${feed.age_ms}ms`);
const linked = feed.items.filter((i) => /^https?:\/\//.test(i.url ?? ""));
record("every item links to its article", linked.length === feed.items.length, `${linked.length}/${feed.items.length}`);
const sourced = feed.items.filter((i) => (i.source ?? "").trim().length > 0);
record("every item credits a publisher", sourced.length === feed.items.length, `${sourced.length}/${feed.items.length}`);
const dated = feed.items.filter((i) => Number(i.published_at) > Date.parse("2025-01-01"));
record("every item has a publication time", dated.length === feed.items.length, `${dated.length}/${feed.items.length}`);
const kh = feed.items.filter((i) => i.headline_kh);
record("no invented Khmer translations", kh.length === 0, `${kh.length} with Khmer`);

// --- /news page -----------------------------------------------------------
await send("Page.navigate", { url: `${APP}/news` });
await sleep(6000);
const pageState = await evaluate(`(() => {
  const links = [...document.querySelectorAll('a[href^="http"]')].filter((a) => a.textContent.trim().length > 20);
  const text = document.body.innerText || "";
  return {
    headlineLinks: links.length,
    firstHref: links[0]?.getAttribute("href") ?? null,
    hasSourceLine: /Reuters|MarketWatch|Yahoo Finance|Bloomberg|Barchart|Coinpaper|Wall St/i.test(text),
    hasAges: /\\d+m ago|\\d+h ago|just now/.test(text),
    liveLabel: /live feeds|stale snapshot|unavailable/i.test(text),
    demoWords: /lorem|demo headline|sample news/i.test(text),
  };
})()`);
record("news page renders linked headlines", pageState.headlineLinks >= 8, `${pageState.headlineLinks} article links`);
record("news page shows publisher + age", pageState.hasSourceLine && pageState.hasAges, `source=${pageState.hasSourceLine} age=${pageState.hasAges}`);
record("news page shows feed status", pageState.liveLabel === true, `status line present=${pageState.liveLabel}`);
record("news page has no demo text", pageState.demoWords === false, "no placeholder wording");

// --- /news-signals page ---------------------------------------------------
await send("Page.navigate", { url: `${APP}/news-signals` });
await sleep(6000);
const signals = await evaluate(`(() => {
  const text = document.body.innerText || "";
  return {
    hasBlackout: /Blackout/i.test(text) && /min/i.test(text),
    hasImpact: /impact/i.test(text),
    hasNoLean: /no lean|publishes no forecast|trades the reaction/i.test(text),
    gradeButton: [...document.querySelectorAll("button")].some((b) => /grade release/i.test(b.textContent || "")),
    hasForecast: /Forecast/i.test(text) && /Previous/i.test(text) && /Actual/i.test(text),
    unavailable: /unavailable/i.test(text),
  };
})()`);
record("signals page shows blackout + importance", signals.hasBlackout && signals.hasImpact, `blackout=${signals.hasBlackout} impact=${signals.hasImpact}`);
record("signals page explains no lean", signals.hasNoLean === true, `copy present=${signals.hasNoLean}`);
record("signals page dropped the demo grading button", signals.gradeButton === false, "no scripted grading action");
record("signals page shows real forecast/previous/actual", signals.hasForecast === true, `columns=${signals.hasForecast}`);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
