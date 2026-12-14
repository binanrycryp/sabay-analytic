/** Check /register works and /workspace renders live data. */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 8800 + Math.floor(Math.random() * 90);
const stamp = Math.random().toString(36).slice(2, 10);

const browser = spawn(EDGE, ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1440,1100", `--user-data-dir=${process.env.TEMP}/sabay-reg-${port}`, "about:blank"], { stdio: "ignore" });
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

// register a brand-new account through the form
await send("Page.navigate", { url: `${APP}/register` });
await sleep(4000);
const filled = await evaluate(`(() => {
  const inputs = [...document.querySelectorAll("input")];
  if (inputs.length < 3) return "only " + inputs.length + " inputs";
  const set = (el, v) => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(el, v);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  };
  const mail = inputs.find((i) => i.type === "email");
  const pass = inputs.filter((i) => i.type === "password");
  const name = inputs.find((i) => i !== mail && i.type !== "password" && i.type !== "checkbox");
  if (name) set(name, "Web Walk");
  set(mail, "reg-${stamp}@desk.test");
  pass.forEach((p) => set(p, "reg-pass-1234"));
  const form = mail.closest("form");
  if (form) form.requestSubmit();
  return "submitted";
})()`);
await sleep(7000);
console.log("register:", filled, "->", await evaluate("location.pathname"));

for (const route of ["/workspace", "/dashboard"]) {
  await send("Page.navigate", { url: APP + route });
  await sleep(6000);
  const info = await evaluate(`(() => {
    const text = (document.querySelector("main") || document.body).innerText;
    return { chars: text.length, head: text.split("\\n").filter(Boolean).slice(0, 6).join(" | "), error: /went wrong|could not be rendered|did not answer/i.test(text) };
  })()`);
  console.log(route, JSON.stringify(info).slice(0, 300));
}

ws.close();
browser.kill();
process.exit(0);
