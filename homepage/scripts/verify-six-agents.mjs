/**
 * Verify the six-agent panel end to end.
 *
 * Checks, in order:
 *  1. the backend publishes exactly five decision types (and maps legacy NO_TRADE);
 *  2. opening the Agents tab runs the six agents;
 *  3. the panel shows all six agents with their own status;
 *  4. the strategy table lists the real (existing) strategy names;
 *  5. the risk validator block and the final decision are on screen;
 *  6. the API returns all six reports and evaluates every registered strategy.
 *
 * Usage: node scripts/verify-six-agents.mjs   (backend :8000, app :3100)
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9900 + Math.floor(Math.random() * 40);
const stamp = Math.random().toString(36).slice(2, 10);

const results = [];
const record = (name, ok, detail) => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
};

// ---------------------------------------------------------------- 1. API
const decisions = (await (await fetch(`${API}/agents/decisions`)).json()).data;
record(
  "five official decision types",
  decisions.decisions.join(",") === "BUY,SELL,BUY_LIMIT,SELL_LIMIT,NO_SETUP",
  decisions.decisions.join(", "),
);
record("legacy NO_TRADE maps to NO_SETUP", decisions.legacy.NO_TRADE === "NO_SETUP", JSON.stringify(decisions.legacy));

// ------------------------------------------------------------ 2. browser
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `six-${stamp}@desk.test`, name: "Six", password: "six-agents-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
if (!token) {
  console.log("FAIL  could not register a test session");
  process.exit(1);
}

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1600,1200",
    `--user-data-dir=${process.env.TEMP}/sixagents-${port}`,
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
    /* still starting */
  }
  await sleep(250);
}
if (!page) {
  console.log("FAIL  browser did not start");
  process.exit(1);
}

const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
const pageErrors = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Runtime.exceptionThrown") {
    pageErrors.push(String(msg.params.exceptionDetails?.exception?.description ?? "").slice(0, 160));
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
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

// open the dock, then the Agents tab (opening the tab is what runs the panel)
await evaluate(`(() => {
  const b = document.querySelector('button[aria-label="Show the read"]');
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(800);
const clickedTab = await evaluate(`(() => {
  const tab = [...document.querySelectorAll("button")].find((b) => (b.textContent || "").trim() === "Agents");
  if (tab) tab.click();
  return Boolean(tab);
})()`);
record("Agents tab exists in the dock", clickedTab === true, `clicked=${clickedTab}`);

// the run takes ~30 s; poll for the strategy table, which only exists once loaded
let snapshot = null;
for (let attempt = 0; attempt < 50 && !snapshot; attempt += 1) {
  await sleep(3000);
  await evaluate(`(() => {
    const tab = [...document.querySelectorAll("button")].find((b) => (b.textContent || "").trim() === "Agents");
    if (tab) tab.click();
    return Boolean(tab);
  })()`);
  snapshot = await evaluate(`(() => {
    const text = document.body.innerText || "";
    if (text.indexOf("Six agents") === -1 && text.indexOf("SIX AGENTS") === -1) return null;
    const lines = text.split(String.fromCharCode(10)).map((l) => l.trim()).filter(Boolean);
    const names = ["BBMA Setups", "Ichimoku Strategy", "Market Structure", "Wyckoff Phase"];
    const rows = names.filter((n) => lines.some((l) => l.indexOf(n) === 0)).length;
    if (rows === 0) return null;
    const expected = ["TECHNICAL ANALYST", "FUNDAMENTAL ANALYST", "SENTIMENT ANALYST", "NEWS ANALYST", "RISK ANALYST", "FINAL DECISION"];
    const upper = text.toUpperCase();
    return JSON.stringify({
      agents: expected.filter((a) => upper.indexOf(a) !== -1),
      rows,
      decision: lines.find((l) => ["BUY", "SELL", "BUY LIMIT", "SELL LIMIT", "NO SETUP"].indexOf(l) !== -1) ?? null,
      hasRisk: ["APPROVED", "REJECTED", "CONDITIONAL", "NOT EVALUATED"].some((s) => upper.indexOf(s) !== -1),
    });
  })()`);
}

if (snapshot) {
  const data = JSON.parse(snapshot);
  record("all six agents are displayed", data.agents.length === 6, data.agents.join(" · "));
  record("strategy table shows the real names", data.rows > 0, `${data.rows} named strategies on screen`);
  record("risk validator status is shown", data.hasRisk === true, "risk block rendered");
  record(
    "final decision is one of the five official values",
    ["BUY", "SELL", "BUY LIMIT", "SELL LIMIT", "NO SETUP"].includes(data.decision),
    `decision=${data.decision}`,
  );
} else {
  record("all six agents are displayed", false, "the panel never loaded in the browser");
}

record("no page errors", pageErrors.length === 0, `errors=${pageErrors.length}`);

// ------------------------------------------------- 3. API contract (once)
const catalog = (await (await fetch(`${API}/strategies`)).json()).data;
const startedAt = Date.now();
const body = await (
  await fetch(`${API}/agents/analyze`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ symbol: "XAUUSD", timeframe: "15m" }),
  })
).json();
const seconds = Math.round((Date.now() - startedAt) / 100) / 10;
const analysis = body.data;
record(
  "API returns six reports",
  Boolean(analysis?.technical && analysis?.fundamental && analysis?.sentiment && analysis?.news && analysis?.risk && analysis?.final),
  `${seconds}s · status ${analysis?.status}`,
);
record(
  "API evaluates every registered strategy",
  analysis?.technical?.strategies?.length === catalog.count,
  `${analysis?.technical?.strategies?.length}/${catalog.count} strategies`,
);
record(
  "API decision is one of the five",
  ["BUY", "SELL", "BUY_LIMIT", "SELL_LIMIT", "NO_SETUP"].includes(analysis?.final?.decision),
  `${analysis?.final?.decision}${analysis?.final?.no_setup_reason ? " · with a reason" : ""}`,
);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
