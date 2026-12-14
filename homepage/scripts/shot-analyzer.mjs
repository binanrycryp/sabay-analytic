/**
 * Capture the analyzer mid-read and after the verdict, for visual review.
 * Usage: node scripts/shot-analyzer.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import fs from "node:fs";
import path from "node:path";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9820 + Math.floor(Math.random() * 40);
const IMAGE = path.resolve("C:/Users/ASUS/sabay/Screenshot 2026-12-08 122611.png");
const LOGIN = { email: "demo@desk.local", password: "demo1234" };

const login = await fetch(`${API}/auth/login`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(LOGIN),
});
const token = ((login.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "")
  .split(";")[0]
  .split("=")[1];

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1500,1250",
    `--user-data-dir=${process.env.TEMP}/shotan-${port}`,
    "about:blank",
  ],
  { stdio: "ignore" },
);
let page;
for (let i = 0; i < 60; i += 1) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = list.find((t) => t.type === "page");
    if (page) break;
  } catch {
    /* starting */
  }
  await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.id && pending.has(msg.id)) {
    pending.get(msg.id)(msg.result);
    pending.delete(msg.id);
  }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => {
  id += 1;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((r) => pending.set(id, r));
};
const evaluate = async (expression) =>
  (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;
const shot = async (name) => {
  const image = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
  fs.writeFileSync(path.join("shots", name), Buffer.from(image.data, "base64"));
  console.log("saved shots/" + name);
};

await send("Page.enable");
await send("DOM.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/chart-analyzer` });
await sleep(11000);
const doc = await send("DOM.getDocument", { depth: -1 });
const input = await send("DOM.querySelector", { nodeId: doc.root.nodeId, selector: 'input[type="file"]' });
await send("DOM.setFileInputFiles", { nodeId: input.nodeId, files: [IMAGE] });
await sleep(1200);
await evaluate(
  `(() => { const b = [...document.querySelectorAll("button")].find((x) => /analyze chart/i.test(x.textContent || "")); if (b) b.click(); return true; })()`,
);
await sleep(3500);
await shot("analyzer-running.png");
for (let i = 0; i < 150; i += 1) {
  await sleep(2000);
  const done = await evaluate(
    `(() => { const t = document.body.innerText || ""; return !/step \\d of \\d/i.test(t) && /What the model saw/i.test(t); })()`,
  );
  if (done) break;
}
await shot("analyzer-verdict.png");
browser.kill();
process.exit(0);
