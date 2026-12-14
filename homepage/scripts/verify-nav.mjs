/** Print the desk sidebar links from a real browser. */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const port = 8600 + Math.floor(Math.random() * 90);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `nav-${Math.random().toString(36).slice(2, 8)}@desk.test`, name: "Nav", password: "nav-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];

const browser = spawn("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1000", `--user-data-dir=${process.env.TEMP}/sabay-nav-${port}`, "about:blank"], { stdio: "ignore" });
let page;
for (let i = 0; i < 40; i += 1) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    page = list.find((t) => t.type === "page");
    if (page) break;
  } catch {
    /* booting */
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
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/dashboard` });
await sleep(6000);

console.log("links:", await evaluate("JSON.stringify([...document.querySelectorAll('aside a')].map((a) => a.getAttribute('href')))"));
console.log("labels:", await evaluate("JSON.stringify([...document.querySelectorAll('aside a')].map((a) => a.textContent.trim()))"));

ws.close();
browser.kill();
process.exit(0);
