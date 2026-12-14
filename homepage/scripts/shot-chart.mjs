/** Capture just the Terminal chart card, for the analyzer vision test. */
import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9050 + Math.floor(Math.random() * 90);
const stamp = Math.random().toString(36).slice(2, 10);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `chart-${stamp}@desk.test`, name: "Chart", password: "chart-pass-1234" }),
});
const raw = (reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1100", `--user-data-dir=${process.env.TEMP}/sabay-chart-${port}`, "about:blank"], { stdio: "ignore" });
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
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false });
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(9000);

// The chart card is the element that holds the lightweight-charts canvas.
const box = await evaluate(`(() => {
  const canvas = document.querySelector("main canvas");
  if (!canvas) return null;
  const card = canvas.closest("div[class*='rounded']") || canvas.parentElement;
  const r = card.getBoundingClientRect();
  // include the card header (symbol · timeframe · source) above the plot
  return { x: Math.max(0, r.x), y: Math.max(0, r.y - 120), w: Math.min(r.width, 1100), h: Math.min(r.height + 130, 760) };
})()`);
if (!box) {
  console.log("no canvas found");
  process.exit(1);
}
await mkdir("shots", { recursive: true });
const shot = await send("Page.captureScreenshot", {
  format: "png",
  clip: { x: box.x, y: box.y, width: box.w, height: box.h, scale: 1 },
});
await writeFile("shots/chart-only.png", Buffer.from(shot.data, "base64"));
console.log("wrote shots/chart-only.png", Math.round(box.w), "x", Math.round(box.h));
ws.close();
browser.kill();
process.exit(0);
