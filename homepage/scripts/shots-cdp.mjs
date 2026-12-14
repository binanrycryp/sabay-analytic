/**
 * Authenticated screenshots over raw CDP (no puppeteer install needed).
 * Usage: node scripts/shots-cdp.mjs
 */
import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9300 + Math.floor(Math.random() * 200);
const stamp = Math.random().toString(36).slice(2, 10);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `shot-${stamp}@desk.test`, name: "Screens", password: "shot-pass-1234" }),
});
const raw = (reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1000", `--user-data-dir=${process.env.TEMP}/sabay-shots-${port}`, "about:blank"], { stdio: "ignore" });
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
await send("Page.enable");
await send("Network.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1.5, mobile: false });
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

await mkdir("shots", { recursive: true });
const routes = [
  ["/dashboard", "shots/dashboard.png"],
  ["/signals", "shots/signals.png"],
  ["/terminal", "shots/terminal.png"],
  ["/track-record", "shots/track-record.png"],
  ["/indicators", "shots/indicators.png"],
];
for (const [route, out] of routes) {
  await send("Page.navigate", { url: APP + route });
  await sleep(4200);
  if (route === "/terminal") {
    await send("Runtime.evaluate", {
      expression: `(() => { const b = [...document.querySelectorAll("button")].find((x) => x.getAttribute("aria-label") === "Show details"); if (b) b.click(); return true; })()`,
    });
    await sleep(1200);
  }
  const shot = await send("Page.captureScreenshot", { format: "png" });
  await writeFile(out, Buffer.from(shot.data, "base64"));
  console.log("wrote", out);
}
ws.close();
browser.kill();
process.exit(0);
