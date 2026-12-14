import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9700 + Math.floor(Math.random() * 30);
const stamp = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `tf-${stamp}@desk.test`, name: "T", password: "tf-debug-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const br = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1100", `--user-data-dir=${process.env.TEMP}/tf-${port}`, "about:blank"], { stdio: "ignore" });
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
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => { id += 1; ws.send(JSON.stringify({ id, method, params })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
const reqs = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.method === "Network.requestWillBeSent" && /timeframe=/.test(m.params.request.url)) reqs.push(m.params.request.url.replace(/^.*\/api\//, "/api/"));
});
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

console.log("TF BUTTONS BEFORE:", await ev(`JSON.stringify([...document.querySelectorAll("button")].filter((b) => /^(1m|5m|15m|30m|1h|4h|1d)$/.test((b.textContent||"").trim())).map((b) => (b.textContent||"").trim() + " :: " + (b.className||"").slice(0, 90)))`));
await ev(`(() => { const b = [...document.querySelectorAll("button")].find((x) => (x.textContent||"").trim() === "1h"); b && b.click(); return !!b; })()`);
await sleep(6000);
console.log("TF BUTTONS AFTER :", await ev(`JSON.stringify([...document.querySelectorAll("button")].filter((b) => /^(1m|5m|15m|30m|1h|4h|1d)$/.test((b.textContent||"").trim())).map((b) => (b.textContent||"").trim() + " :: " + (b.className||"").slice(0, 90)))`));
console.log("REQS AFTER 1h CLICK:", JSON.stringify(reqs.slice(-6)));
console.log("ACTIVE TF:", await ev(`(() => { const b=[...document.querySelectorAll("button")].filter((x)=>/^(1m|5m|15m|30m|1h|4h|1d)$/.test((x.textContent||"").trim())); const act=b.filter((x)=>/bg-\[#16170f\]/.test(x.className)); return JSON.stringify(act.map((x)=>(x.textContent||"").trim())); })()`));
await sleep(8000);
console.log("ACTIVE TF +8s:", await ev(`(() => { const b=[...document.querySelectorAll("button")].filter((x)=>/^(1m|5m|15m|30m|1h|4h|1d)$/.test((x.textContent||"").trim())); const act=b.filter((x)=>/bg-\[#16170f\]/.test(x.className)); return JSON.stringify(act.map((x)=>(x.textContent||"").trim())); })()`));
console.log("VIEW:", await ev(`document.querySelector('[aria-label="Price chart"]')?.dataset.view ?? null`));

await ev(`(() => { const row = [...document.querySelectorAll("button")].find((b) => /BTCUSDT/.test(b.textContent||"") && /Bitcoin/.test(b.textContent||"")); row && row.click(); return !!row; })()`);
await sleep(6000);
console.log("BINANCE SPANS:", await ev(`JSON.stringify([...document.querySelectorAll("span")].map((n) => (n.textContent||"").trim()).filter((t) => /binance|polled|smdi|live/i.test(t) && t.length < 60).slice(0, 10))`));
console.log("HAS MAIN:", await ev(`JSON.stringify([...document.querySelectorAll("main span")].map((n) => (n.textContent||"").trim()).filter((t) => /binance/i.test(t)).slice(0,5))`));
br.kill();
