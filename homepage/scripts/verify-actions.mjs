/**
 * Exercise the product's write paths through the UI: Analyze, create alert,
 * best-setup analyze, backtest run and one chat question.
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9700 + Math.floor(Math.random() * 200);

const email = `act-${Math.random().toString(36).slice(2, 10)}@desk.test`;
const secret = "act-pass-1234";
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email, name: "Actions", password: secret }),
});
const raw = (reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1100", `--user-data-dir=${process.env.TEMP}/sabay-act-${port}`, "about:blank"], { stdio: "ignore" });
async function target() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page;
    } catch {}
    await sleep(250);
  }
  throw new Error("no page");
}
const page = await target();
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.addEventListener("message", (e) => {
  const msg = JSON.parse(e.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg.result); pending.delete(msg.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (m, p = {}) => { id += 1; ws.send(JSON.stringify({ id, method: m, params: p })); return new Promise((r) => pending.set(id, r)); };
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

const clickText = (text) => `(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => (b.textContent || "").trim().toLowerCase().includes(${JSON.stringify(text.toLowerCase())}));
  if (!btn) return "not-found";
  btn.click();
  return "clicked";
})()`;

// 1) terminal analyze
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(3000);
console.log("terminal analyze:", await evaluate(clickText("analyze")));
await sleep(7000);
console.log("  card:", await evaluate(`(() => {
  const t = document.body.innerText;
  const m = t.match(/entry · R:R ([0-9.]+)/i) || t.match(/R:R ([0-9.]+)/i);
  const refused = t.includes("Desk declined to publish");
  return { hasCard: /BUY|SELL/.test(t) && /TP 1|tp1/i.test(t), rr: m ? m[1] : null, refused };
})()`));

// 2) alert creation
await send("Page.navigate", { url: `${APP}/alerts` });
await sleep(2800);
const wired = await evaluate(`(() => {
  const input = [...document.querySelectorAll("input")].find((i) => i.inputMode === "decimal");
  if (!input) return "no-input";
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(input, "2450");
  input.dispatchEvent(new Event("input", { bubbles: true }));
  return "filled";
})()`);
console.log("alert fill:", wired, "| create:", await evaluate(clickText("create alert")));
await sleep(2500);
console.log("  rows:", await evaluate(`document.body.innerText.includes("2450")`));

// 3) best setup analyze
await send("Page.navigate", { url: `${APP}/best-setup` });
await sleep(3000);
console.log("best-setup analyze:", await evaluate(clickText("analyze")));
await sleep(7000);
console.log("  card:", await evaluate(`/entry [0-9]/.test(document.body.innerText)`));

// 4) backtest
await send("Page.navigate", { url: `${APP}/backtest` });
await sleep(2800);
console.log("backtest run:", await evaluate(clickText("run backtest")));
await sleep(9000);
console.log("  metrics:", await evaluate(`(() => {
  const t = document.body.innerText;
  return { trades: /Trades/.test(t), drawdown: /Max drawdown/.test(t), error: t.includes("The desk API did not answer") };
})()`));

// 5) chat
await send("Page.navigate", { url: `${APP}/ai-chat` });
await sleep(2800);
const asked = await evaluate(`(() => {
  const input = [...document.querySelectorAll("input")].find((i) => (i.placeholder || "").toLowerCase().includes("invalidates"));
  if (!input) return "no-input";
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(input, "What does my latest card say?");
  input.dispatchEvent(new Event("input", { bubbles: true }));
  return "filled";
})()`);
await sleep(400);
console.log("chat fill:", asked, "| send:", await evaluate(clickText("send")));
await sleep(8000);
console.log("  answer:", await evaluate(`(() => {
  const bubbles = [...document.querySelectorAll("div")].filter((d) => d.className.includes("rounded-xl") && d.className.includes("px-3.5"));
  return bubbles.length >= 2 ? bubbles[bubbles.length - 1].innerText.slice(0, 120) : null;
})()`));

ws.close();
browser.kill();
