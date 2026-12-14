/**
 * End-to-end check of the Chart Analyzer page: upload a real screenshot, press
 * Analyze, and read back what the page shows.
 */
import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { setTimeout as sleep } from "node:timers/promises";
import { resolve } from "node:path";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 8900 + Math.floor(Math.random() * 90);
const stamp = Math.random().toString(36).slice(2, 10);
const FILE = resolve("shots/chart-only.png");

// Fresh account, promoted to VIP through the real billing flow.
const email = `an-${stamp}@desk.test`;
const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email, name: "Analyzer", password: "an-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];
const authed = (path, body) =>
  fetch(API + path, {
    method: "POST",
    headers: { "content-type": "application/json", Cookie: `spt_session=${token}` },
    body: JSON.stringify(body ?? {}),
  });
const checkout = await authed("/billing/checkout", { plan: "vip", cycle: "monthly" });
const reference = (await checkout.json())?.data?.subscription?.reference;
await authed("/billing/confirm", { reference });
const me = await (await fetch(`${API}/me`, { headers: { Cookie: `spt_session=${token}` } })).json();
console.log("plan:", me?.data?.user?.plan, "| analyzer:", JSON.stringify(me?.data?.usage?.analyzer));

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1200", `--user-data-dir=${process.env.TEMP}/sabay-an-${port}`, "about:blank"], { stdio: "ignore" });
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
await send("DOM.enable");
await send("Network.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/chart-analyzer` });
await sleep(4000);

let attached = false;
for (let attempt = 0; attempt < 3 && !attached; attempt += 1) {
  const doc = await send("DOM.getDocument", { depth: -1 });
  const node = await send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: 'input[type="file"]' });
  if (node?.nodeId) await send("DOM.setFileInputFiles", { files: [FILE], nodeId: node.nodeId });
  await sleep(1500);
  attached = await evaluate(`document.body.innerText.includes("ready to read")`);
}
console.log("file attached:", attached);
const probe = await evaluate(`(async () => {
  const r = await fetch("/api/desk/chart-analyzer/analyze", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ symbol: "XAUUSD", timeframe: "15m", filename: "probe.png", size_bytes: 2048, platform: "MT5" }),
  });
  return r.status + " " + (await r.text()).slice(0, 120);
})()`);
console.log("direct probe:", probe);

await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").toLowerCase().includes("analyze screenshot"));
  if (b) b.click();
  return true;
})()`);

let text = "";
for (let i = 0; i < 45; i += 1) {
  await sleep(2000);
  text = await evaluate("(document.querySelector('main') || document.body).innerText");
  if (/Image read \(|engine only/.test(text) && /Engine card/.test(text)) break;
}
console.log("---- page text ----");
console.log(String(text).split("\n").filter((line) => line.trim()).slice(2, 34).join("\n"));

await mkdir("shots", { recursive: true });
const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
await writeFile("shots/analyzer-result.png", Buffer.from(shot.data, "base64"));
console.log("wrote shots/analyzer-result.png");
ws.close();
browser.kill();
process.exit(0);
