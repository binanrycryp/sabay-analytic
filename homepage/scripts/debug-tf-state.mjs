import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9780 + Math.floor(Math.random() * 15);
const st = Math.random().toString(36).slice(2, 8);
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `tf2-${st}@desk.test`, name: "T", password: "tf-debug-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const br = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1100", `--user-data-dir=${process.env.TEMP}/tf2-${port}`, "about:blank"], { stdio: "ignore" });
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
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m.result); pend.delete(m.id); }
});
const problems = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.method === "Runtime.exceptionThrown") problems.push("EXC: " + (m.params.exceptionDetails?.exception?.description ?? m.params.exceptionDetails?.text ?? "").slice(0, 300));
  if (m.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(m.params.type)) {
    problems.push(m.params.type.toUpperCase() + ": " + (m.params.args || []).map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 260));
  }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (m, p = {}) => { id += 1; ws.send(JSON.stringify({ id, method: m, params: p })); return new Promise((r) => pend.set(id, r)); };
const ev = async (x) => (await send("Runtime.evaluate", { expression: x, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Runtime.enable");
await send("Page.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

const tfSeen = () => ev(`(() => {
  const t = document.body.innerText || "";
  const set = new Set();
  for (const m of t.matchAll(/XAUUSD \\u00b7 (1m|5m|15m|30m|1h|4h|1d)/g)) set.add(m[1]);
  const active = [...document.querySelectorAll("button")]
    .filter((b) => /^(1m|5m|15m|30m|1h|4h|1d)$/.test((b.textContent || "").trim()))
    .filter((b) => /bg-\\[#16170f\\]\\/\\[0\\.10\\]/.test(b.className))
    .map((b) => (b.textContent || "").trim());
  return JSON.stringify({ labels: [...set], activeButtons: active });
})()`);

console.log("BEFORE:", await tfSeen());
await ev(`(() => { const el = document.querySelector('[aria-label="Price chart"]'); if (el) el.__probe = 42; return !!el; })()`);
await ev(`(() => { const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim() === "1h"); b && b.click(); return !!b; })()`);
await sleep(6000);
console.log("AFTER 1h:", await tfSeen());
console.log("CHART ELEMENT SURVIVED:", await ev(`document.querySelector('[aria-label="Price chart"]')?.__probe === 42`));
console.log("TIMEFRAME BUTTONS:", await ev(`JSON.stringify([...document.querySelectorAll("button")].filter((b)=>/^(1m|5m|15m|30m|1h|4h|1d)$/.test((b.textContent||"").trim())).map((b)=>(b.textContent||"").trim()))`));
console.log("PROBLEMS:", JSON.stringify(problems.slice(0, 6), null, 1));
br.kill();
