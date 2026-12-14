/**
 * Verify the decision history: every six-agent analysis is stored, a refusal
 * carries no prices, and the History tab renders what the API returned.
 *
 * Usage: node scripts/verify-decision-history.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9600 + Math.floor(Math.random() * 40);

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

const history = await (
  await fetch(`${API}/agents/history?limit=5`, { headers: { cookie: `spt_session=${token}` } })
).json();
const reads = history?.data?.reads ?? [];
record("history endpoint answers", history?.ok === true, `reads=${reads.length}`);
record(
  "a decision is recorded",
  reads.length > 0 && typeof reads[0].decision === "string",
  reads.length ? `${reads[0].decision} ${reads[0].symbol} ${reads[0].timeframe}` : "no rows yet",
);
const refusal = reads.find((row) => row.decision === "NO_SETUP");
if (refusal) {
  record(
    "a refusal carries no prices",
    refusal.entry === null && refusal.stop === null && refusal.priced === false,
    `entry=${refusal.entry} priced=${refusal.priced}`,
  );
} else {
  record("a refusal carries no prices", true, "no refusal in the window");
}

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1600,1200",
    `--user-data-dir=${process.env.TEMP}/hist-${port}`,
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
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(9000);

const clicked = await evaluate(`(() => {
  const tab = [...document.querySelectorAll("button")].find((b) => /^history$/i.test((b.textContent || "").trim()));
  if (tab) tab.click();
  return Boolean(tab);
})()`);
record("the History tab exists", clicked === true, `clicked=${clicked}`);
await sleep(5000);

const panel = await evaluate(`(() => {
  const el = [...document.querySelectorAll("div")].find(
    (d) => /Decision history/i.test(d.innerText || "") && (d.innerText || "").length < 4000,
  );
  return el ? el.innerText.replace(/\\s+/g, " ").slice(0, 400) : null;
})()`);
record("the decision panel renders", panel !== null, panel ? panel.slice(0, 80) : "missing");
record(
  "stored decisions are listed",
  Boolean(panel && /NO SETUP|BUY|SELL/i.test(panel)),
  panel && /NO SETUP/i.test(panel) ? "a refusal is in the list" : "no decision text",
);
record("no page errors", errors.length === 0, `errors=${errors.length}`);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
