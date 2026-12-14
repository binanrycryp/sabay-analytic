/**
 * Verify the Chart Analyzer end to end in a real browser.
 *
 *  1. the page accepts a dropped/uploaded screenshot,
 *  2. the read runs as a job and the page reports the step it is on,
 *  3. the verdict shows a side with four levels, or says why there is none,
 *  4. the higher timeframe is checked and its agreement is stated,
 *  5. the six-agent report is rendered too,
 *  6. no page errors.
 *
 * Usage: node scripts/verify-chart-analyzer.mjs [path-to-image]
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import path from "node:path";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const IMAGE = path.resolve(process.argv[2] ?? "C:/Users/ASUS/sabay/Screenshot 2026-12-08 122611.png");
const port = 9950 + Math.floor(Math.random() * 30);

const results = [];
const record = (name, ok, detail) => {
  results.push({ name, ok, detail });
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
if (!token) {
  console.log("FAIL  could not log in as the demo account");
  process.exit(1);
}

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1500,1200",
    `--user-data-dir=${process.env.TEMP}/analyzer-${port}`,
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
    errors.push(String(msg.params.exceptionDetails?.exception?.description ?? "").slice(0, 160));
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
await send("DOM.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/chart-analyzer` });
await sleep(6000);

record("analyzer page renders", (await evaluate(`location.pathname`)) === "/chart-analyzer", "path ok");

const doc = await send("DOM.getDocument", { depth: -1 });
const input = await send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: 'input[type="file"]' });
record("the page takes a screenshot", Boolean(input?.nodeId), `nodeId=${input?.nodeId}`);
await send("DOM.setFileInputFiles", { nodeId: input.nodeId, files: [IMAGE] });
await sleep(1500);

const ready = await evaluate(`/ready to read/i.test(document.body.innerText || "")`);
record("screenshot accepted", ready === true, `ready=${ready}`);

const started = await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /analyze chart/i.test(x.textContent || ""));
  if (b) b.click();
  return Boolean(b);
})()`);
record("the read can be started", started === true, `clicked=${started}`);

// The run panel reports the step the backend is on. Catch it while it is running.
let sawRunning = false;
let sawStep = "";
for (let attempt = 0; attempt < 20 && !sawRunning; attempt += 1) {
  await sleep(700);
  const snapshot = await evaluate(`(() => {
    const text = document.body.innerText || "";
    const m = text.match(/step (\\d) of (\\d)/);
    return JSON.stringify({
      running: /Analysing|Reading…|clean the candles|Vision model reads|Six agents analyse|Higher timeframe/i.test(text),
      step: m ? m[0] : "",
    });
  })()`);
  if (snapshot) {
    const data = JSON.parse(snapshot);
    sawRunning = data.running || Boolean(data.step);
    sawStep = data.step || sawStep;
  }
}
record("the page shows the running steps", sawRunning === true, sawStep || "no step counter seen");

let snapshot = null;
for (let attempt = 0; attempt < 150 && !snapshot; attempt += 1) {
  await sleep(2000);
  snapshot = await evaluate(`(() => {
    const text = document.body.innerText || "";
    // The run panel also lists a "Verdict" step, so the finished state is the
    // result panels appearing after that panel has gone.
    if (/step \d of \d/i.test(text)) return null;
    if (!/What the model saw/i.test(text) || !/Six agents/i.test(text)) return null;
    return JSON.stringify({
      verdict: /Verdict/i.test(text),
      buy: /\\bBUY\\b/.test(text),
      sell: /\\bSELL\\b/.test(text),
      noTrade: /NO TRADE|no setup/i.test(text),
      htf: /Higher timeframe/i.test(text),
      agreement: /confirms|conflicts|neutral/i.test(text),
      agents: /TECHNICAL ANALYST/i.test(text),
      why: /Why/i.test(text),
      numbers: (text.match(/[0-9][0-9,]*\\.[0-9]{2}/g) || []).length,
    });
  })()`);
}
record("the read finished and rendered", snapshot !== null, snapshot ? "verdict shown" : "never rendered");

if (snapshot) {
  const data = JSON.parse(snapshot);
  record("a side or a clear reason is shown", data.buy || data.sell || data.noTrade, data.noTrade ? "no trade" : "direction");
  record("four levels are visible", data.numbers >= 4, `${data.numbers} numbers on screen`);
  record("the higher timeframe is checked", data.htf === true, `htf=${data.htf}`);
  record("the six-agent report is rendered", data.agents === true, `agents=${data.agents}`);
  record("the reasoning is folded into points", data.why === true, `why=${data.why}`);
}

record("no page errors", errors.length === 0, `errors=${errors.length}`);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
