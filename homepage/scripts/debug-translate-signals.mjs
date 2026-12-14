/** Debug: does the news-signals page translate, and what does it show? */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9680 + Math.floor(Math.random() * 30);

const login = await fetch(`${API}/auth/login`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
});
const token = ((login.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "")
  .split(";")[0]
  .split("=")[1];

const browser = spawn(
  EDGE,
  ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1500,1200", `--user-data-dir=${process.env.TEMP}/dbg-${port}`, "about:blank"],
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
const net = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Network.responseReceived" && /translate|\/api\/desk/.test(msg.params.response.url)) net.push(msg.params.response.status + " " + msg.params.response.url.replace("http://localhost:3100",""));
  if (msg.method === "Runtime.exceptionThrown") net.push("ERR " + String(msg.params.exceptionDetails?.exception?.description||"").slice(0,140));
  if (msg.method === "Runtime.consoleAPICalled") net.push("LOG " + (msg.params.args||[]).map((a)=>a.value).join(" ").slice(0,140));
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
await send("Runtime.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/news-signals` });
await sleep(1500);
await evaluate("localStorage.clear()");
await send("Page.reload", {});
await sleep(12000);

console.log("toggle present:", await evaluate(`[...document.querySelectorAll("button")].some((b) => (b.textContent || "").trim() === "ខ្មែរ")`));
console.log("rows with clock:", await evaluate(`(document.body.innerText.match(/GMT\\+7/g) || []).length`));
const clicked = await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim() === "ខ្មែរ");
  if (b) b.click();
  return Boolean(b);
})()`);
console.log("clicked:", clicked);
await sleep(14000);
console.log("translate calls:", net);
const body = await evaluate(`document.body.innerText || ""`);
console.log("khmer chars:", (body.match(/[\u1780-\u17FF]/g) || []).length);
const at = body.search(/[\u1780-\u17FF]/);
console.log("context:", String(body.slice(Math.max(0, at - 160), at + 220)).split("\n").join(" | "));
browser.kill();
process.exit(0);
