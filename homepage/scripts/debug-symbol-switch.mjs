import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9820 + Math.floor(Math.random() * 20);
const st = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `ss-${st}@desk.test`, name: "S", password: "sym-debug-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const br = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1100", `--user-data-dir=${process.env.TEMP}/ss-${port}`, "about:blank"], { stdio: "ignore" });
let page;
for (let i = 0; i < 40; i += 1) {
  try {
    const l = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = l.find((t) => t.type === "page");
    if (page) break;
  } catch {}
  await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pend = new Map();
const problems = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") problems.push("EXC " + String(m.params.exceptionDetails?.exception?.description ?? "").slice(0, 200));
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (m, p = {}) => { id += 1; ws.send(JSON.stringify({ id, method: m, params: p })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Runtime.enable");
await send("Page.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

const rows = await ev(`JSON.stringify([...document.querySelectorAll("button")].filter((b) => /BTCUSDT|XAUUSD|GBPUSD/.test(b.textContent || "")).slice(0, 8).map((b) => (b.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 60)))`);
console.log("ROWS:", rows);
const clicked = await ev(`(() => { const row = [...document.querySelectorAll("button")].find((b) => /BTCUSDT/.test(b.textContent || "") && /Bitcoin/i.test(b.textContent || "")); if (!row) return "not-found"; row.click(); return (row.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 60); })()`);
console.log("CLICKED:", clicked);
for (let attempt = 0; attempt < 6; attempt += 1) {
  await sleep(2500);
  const state = await ev(`(() => {
    const dot = String.fromCharCode(183);
    const lines = (document.body.innerText || "").split(String.fromCharCode(10)).map((l) => l.trim()).filter(Boolean);
    return JSON.stringify({
      binance: lines.filter((l) => /binance/i.test(l)).slice(0, 3),
      badge: lines.filter((l) => new RegExp(dot + " (connected|polled|live)", "i").test(l)).slice(0, 3),
      symbol: lines.filter((l) => /^BTCUSDT$|^XAUUSD$/.test(l)).slice(0, 3),
      errors: (window.__errs || []).length,
    });
  })()`);
  console.log(`T+${(attempt + 1) * 2.5}s`, state);
}
console.log("PROBLEMS:", problems.slice(0, 3));
br.kill();
