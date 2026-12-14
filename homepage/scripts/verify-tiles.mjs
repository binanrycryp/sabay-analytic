/**
 * Confirm the Terminal's indicator tiles carry server-computed values.
 * Usage: node scripts/verify-tiles.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9200 + Math.floor(Math.random() * 90);
const stamp = Math.random().toString(36).slice(2, 10);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `tiles-${stamp}@desk.test`, name: "Tiles", password: "tiles-pass-1234" }),
});
const raw = (reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1000", `--user-data-dir=${process.env.TEMP}/sabay-tiles-${port}`, "about:blank"], { stdio: "ignore" });
async function target() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page;
    } catch {}
    await sleep(250);
  }
  throw new Error("browser did not start");
}
const page = await target();
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg.result); pending.delete(msg.id); }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => {
  id += 1;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((r) => pending.set(id, r));
};
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;

await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(5000);

await evaluate(`(() => {
  const scope = document.querySelector("main") || document;
  const b = [...scope.querySelectorAll("button")].find((x) => (x.textContent || "").trim().toLowerCase() === "analyze");
  if (b) b.click();
  return true;
})()`);
await sleep(8000);

const opened = await evaluate(`(() => {
  const btns = [...document.querySelectorAll("button")];
  const b = btns.find((x) => (x.getAttribute("aria-label") || "").toLowerCase().includes("toggle details"));
  if (!b) return "no-toggle";
  if (b.getAttribute("aria-expanded") === "false") b.click();
  return "open";
})()`);
await sleep(2500);
const tiles = await evaluate(`(() => {
  const text = (document.querySelector("main") || document.body).innerText;
  const grab = (label) => {
    const m = text.split("\\n");
    const i = m.findIndex((l) => l.trim().toUpperCase().startsWith(label));
    return i >= 0 ? m.slice(i, i + 3) : null;
  };
  return { rsi: grab("RSI (14)"), macd: grab("MACD"), ema: grab("EMA 20"), atr: grab("ATR (14)") };
})()`);
console.log("toggle:", opened);
const levels = await evaluate(`(() => {
  const panel = [...document.querySelectorAll("main *")].find((el) => /^ENTRY$/i.test((el.textContent || "").trim()));
  const host = panel ? panel.closest("div").parentElement : null;
  return host ? host.innerText.replace(/\n+/g, " | ").slice(0, 160) : "levels not found";
})()`);
console.log("levels:", JSON.stringify(levels));
console.log("tiles:", JSON.stringify(tiles));
ws.close();
browser.kill();
process.exit(0);
