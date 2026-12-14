/** Debug: why does the News page not translate in this run? */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9710 + Math.floor(Math.random() * 20);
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
  ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1400,1000", `--user-data-dir=${process.env.TEMP}/dbgk-${port}`, "about:blank"],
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
const events = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Runtime.consoleAPICalled") {
    events.push("LOG " + (msg.params.args ?? []).map((a) => a.value).join(" ").slice(0, 160));
  }
  if (msg.method === "Runtime.exceptionThrown") {
    events.push("ERR " + String(msg.params.exceptionDetails?.exception?.description ?? "").slice(0, 200));
  }
  if (msg.method === "Network.requestWillBeSent" && /desk\/translate/.test(msg.params.request.url)) {
    events.push("REQ " + msg.params.request.method + " " + msg.params.request.url.replace(APP, "") + " bytes=" + (msg.params.request.postData || "").length);
  }
  if (msg.method === "Network.loadingFailed") {
    events.push("FAIL " + msg.params.errorText + " " + String(msg.params.blockedReason || ""));
  }
  if (msg.method === "Network.responseReceived" && /desk\/(translate|news)/.test(msg.params.response.url)) {
    events.push(`NET ${msg.params.response.status} ${msg.params.response.url.replace(APP, "")}`);
  }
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
await send("Page.navigate", { url: `${APP}/news` });
await sleep(9000);

console.log("buttons:", await evaluate(`JSON.stringify([...document.querySelectorAll("button")].map((b) => (b.textContent || "").trim()).filter((t) => t === "EN" || t.length < 6).slice(0, 8))`));
const clicked = await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim() === "ខ្មែរ");
  if (b) b.click();
  return Boolean(b);
})()`);
console.log("clicked:", clicked);
await sleep(12000);
console.log("events:", events.slice(-12));
console.log("pressed:", await evaluate(`JSON.stringify([...document.querySelectorAll("button[aria-pressed]")].map((b) => [ (b.textContent||"").trim(), b.getAttribute("aria-pressed") ]))`));
console.log("translating pill:", await evaluate(`/translating/i.test(document.body.innerText||"")`));
console.log("localStorage:", await evaluate(`localStorage.getItem("spt-lang")`));
const err = await evaluate(`(() => {
  const text = document.body.innerText || "";
  const i = text.search(/translate|unavailable|stayed in English/i);
  return i >= 0 ? text.slice(Math.max(0, i - 80), i + 160).split("\\n").join(" | ") : "no error text";
})()`);
console.log("ui:", err);
console.log("khmer chars:", await evaluate(`((document.body.innerText || "").match(/[\\u1780-\\u17FF]/g) || []).length`));
browser.kill();
process.exit(0);
