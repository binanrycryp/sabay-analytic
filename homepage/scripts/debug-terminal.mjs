/** Load /terminal and print any browser errors, then the page text. */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9100 + Math.floor(Math.random() * 90);
const stamp = Math.random().toString(36).slice(2, 10);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `err-${stamp}@desk.test`, name: "Err", password: "err-pass-1234" }),
});
const raw = (reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1000", `--user-data-dir=${process.env.TEMP}/sabay-err-${port}`, "about:blank"], { stdio: "ignore" });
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
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg.result); pending.delete(msg.id); return; }
  if (msg.method === "Runtime.exceptionThrown") {
    const d = msg.params.exceptionDetails;
    console.log("EXCEPTION:", d.exception?.description?.split("\n").slice(0, 4).join(" | ") ?? d.text);
  }
  if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
    console.log("CONSOLE ERROR:", msg.params.args.map((a) => a.value ?? a.description).join(" ").slice(0, 300));
  }
});
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
const send = (method, params = {}) => {
  id += 1;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((r) => pending.set(id, r));
};
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;

await send("Runtime.enable");
await send("Log.enable");
await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(6000);
const digest = await evaluate("(() => { const el = document.querySelector('[data-nextjs-error-digest], nextjs-portal'); return el ? el.outerHTML.slice(0, 400) : null; })()");
console.log("digest:", digest);
console.log("text:", String(await evaluate("(document.querySelector('main') || document.body).innerText")).slice(0, 400));
ws.close();
browser.kill();
process.exit(0);
