import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9490 + Math.floor(Math.random() * 30);
const stamp = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `d3-${stamp}@desk.test`, name: "D", password: "dom-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const br = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1500,1000", `--user-data-dir=${process.env.TEMP}/d3-${port}`, "about:blank"], { stdio: "ignore" });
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
  if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
    console.log("CONSOLE_ERROR", JSON.stringify(m.params.args.map((a) => a.value ?? a.description)).slice(0, 300));
  }
  if (m.method === "Log.entryAdded") console.log("LOG", m.params.entry.level, m.params.entry.text?.slice(0, 200));
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => { id += 1; ws.send(JSON.stringify({ id, method, params })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Runtime.enable");
await send("Log.enable");
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(6000);

await ev(`window.__es = {open:false, events:[], error:null}; window.__src = new EventSource('/api/desk/markets/stream?symbol=XAUUSD&timeframe=15m');
window.__src.onopen = () => { window.__es.open = true; };
window.__src.onerror = (e) => { window.__es.error = String(e.type) + ' readyState=' + window.__src.readyState; };
for (const name of ['status','tick','candle']) { window.__src.addEventListener(name, (e) => { window.__es.events.push(name + ':' + e.data.slice(0,80)); }); }
true`);
await sleep(6000);
console.log("ES", await ev("JSON.stringify(window.__es)"));
console.log("READY", await ev("window.__src && window.__src.readyState"));
br.kill();
