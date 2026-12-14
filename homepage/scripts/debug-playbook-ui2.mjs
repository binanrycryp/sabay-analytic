import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9640 + Math.floor(Math.random() * 30);
const stamp = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `dbg2-${stamp}@desk.test`, name: "D", password: "debug-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const br = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1200", `--user-data-dir=${process.env.TEMP}/dbg2-${port}`, "about:blank"], { stdio: "ignore" });
let page;
for (let i = 0; i < 40; i += 1) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = list.find((t) => t.type === "page");
    if (page) break;
  } catch {}
  await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pend = new Map();
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.method === "Network.responseReceived" && /markets\/analysis/.test(m.params.response.url)) {
    globalThis.lastAnalysis = m.params.requestId;
  }
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => { id += 1; ws.send(JSON.stringify({ id, method, params })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

await ev(`(() => { const b = [...document.querySelectorAll("button")].find((x) => /advanced/i.test(x.textContent||"")); b && b.click(); return !!b; })()`);
await sleep(700);
await ev(`(() => { const s = [...document.querySelectorAll("select")].find((x) => [...x.options].some((o) => /Auto \\(AI/.test(o.textContent||""))); s.value="bbma.setups"; s.dispatchEvent(new Event("change",{bubbles:true})); return s.value; })()`);
await sleep(500);
await ev(`(() => { const b = document.querySelector('button[aria-label="Show the read"]'); b && b.click(); return !!b; })()`);
await sleep(500);
await ev(`(() => { const b = [...document.querySelectorAll("button")].find((x) => /^analyze$/i.test((x.textContent||"").trim())); b && b.click(); return !!b; })()`);
await sleep(8000);
await ev(`(() => { const b = [...document.querySelectorAll("button")].find((x) => /^analysis$/i.test((x.textContent||"").trim())); b && b.click(); return !!b; })()`);
await sleep(2500);

const dockText = await ev(`(() => {
  const sections = [...document.querySelectorAll("section")];
  const dock = sections[sections.length - 1];
  return (dock?.innerText || "").replace(/\\s+/g, " ").slice(0, 900);
})()`);
console.log("DOCK:", dockText);
if (globalThis.lastAnalysis) {
  const body = await send("Network.getResponseBody", { requestId: globalThis.lastAnalysis });
  const text = body?.result?.body ?? "";
  console.log("RESP_HAS_STRATEGY:", /"strategy":\{/.test(text), "| len", text.length);
}
const probe = await ev(`fetch("/api/desk/markets/analysis?symbol=XAUUSD&timeframe=15m&risk=Medium&playbook=bbma.setups", { cache: "no-store" }).then(r => r.json()).then(b => JSON.stringify({ ok: b.ok, strategy: b.data && b.data.strategy ? b.data.strategy.id : null, keys: b.data ? Object.keys(b.data).length : 0 }))`);
console.log("PROBE:", probe);
const hasStrategy = await ev(`(() => { const t = document.body.innerText || ""; return JSON.stringify({ strategyBlock: /Strategy · /.test(t), aiReasoning: /AI REASONING/i.test(t) || /AI reasoning/.test(t), finalDecision: /FINAL DECISION|Final decision/.test(t), tabs: [...document.querySelectorAll('button')].filter(b=>/^(Analysis|Scan|History|News)$/.test((b.textContent||"").trim())).map(b=>((b.className||"").includes("bg-")?"*":"")+(b.textContent||"").trim()) }); })()`);
console.log("HAS_STRATEGY_BLOCK:", hasStrategy);
br.kill();
