/** Screenshot the News and News-signals pages in Khmer. */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import fs from "node:fs";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9740 + Math.floor(Math.random() * 30);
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
    "--window-size=1500,1300",
    `--user-data-dir=${process.env.TEMP}/kh-${port}`,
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

await send("Page.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

for (const [path, name] of [
  ["/news", "news-khmer.png"],
  ["/news-signals", "news-signals-khmer.png"],
]) {
  await send("Page.navigate", { url: `${APP}${path}` });
  await sleep(1500);
  await evaluate(`localStorage.setItem("spt-lang","km")`);
  await send("Page.reload", {});
  await sleep(16000);
  const image = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  fs.writeFileSync(`shots/${name}`, Buffer.from(image.data, "base64"));
  console.log("saved shots/" + name);
}
browser.kill();
process.exit(0);
