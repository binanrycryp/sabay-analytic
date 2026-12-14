import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9895 + Math.floor(Math.random() * 10);
const st = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `dbg-${st}@desk.test`, name: "D", password: "dbg-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1200", `--user-data-dir=${process.env.TEMP}/dbg6-${port}`, "about:blank"], { stdio: "ignore" });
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
const calls = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Network.responseReceived" && /agents\/analyze/.test(msg.params.response.url)) {
    calls.push(`${msg.params.response.status} ${msg.params.response.url}`);
  }
  if (msg.id && pend.has(msg.id)) { pend.get(msg.id)(msg.result); pend.delete(msg.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (m, p = {}) => { id += 1; ws.send(JSON.stringify({ id, method: m, params: p })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Runtime.enable");
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

console.log("TABS BEFORE:", await ev(`JSON.stringify([...document.querySelectorAll("button")].map(b=>(b.textContent||"").trim()).filter(t=>/^(Analysis|Agents|Scan|History|News)$/.test(t)))`));
await ev(`(() => { const b = document.querySelector('button[aria-label="Show the read"]'); if (b) b.click(); return !!b; })()`);
await sleep(800);
console.log("TABS AFTER OPEN:", await ev(`JSON.stringify([...document.querySelectorAll("button")].map(b=>(b.textContent||"").trim()).filter(t=>/^(Analysis|Agents|Scan|History|News)$/.test(t)))`));

// click the Agents tab without pressing Analyse (the tab must run the panel)
await ev(`(() => { const t=[...document.querySelectorAll("button")].find(b=>(b.textContent||"").trim()==="Agents"); if(t) t.click(); return !!t; })()`);
for (let i = 0; i < 20; i += 1) {
  await sleep(3000);
  if (calls.length) break;
}
console.log("NETWORK:", calls);
console.log("TAB FOUND:", await ev(`[...document.querySelectorAll("button")].some(b=>(b.textContent||"").trim()==="Agents")`));
await ev(`(() => { const t=[...document.querySelectorAll("button")].find(b=>(b.textContent||"").trim()==="Agents"); if(t) t.click(); return !!t; })()`);
await sleep(2500);
console.log("PANEL HEADER PRESENT:", await ev(`/six agents/i.test(document.body.innerText||"")`));
console.log("PANEL SNIPPET:", (await ev(`(() => { const t=(document.body.innerText||""); const i=t.toLowerCase().indexOf("six agents"); return i===-1 ? t.slice(0,200) : t.slice(i, i+4000); })()`) ?? "").replace(/\n+/g, " | "));
browser.kill();
