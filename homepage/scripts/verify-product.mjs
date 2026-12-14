/**
 * Walk every product page in a real browser and report what it rendered.
 *
 * Registers a throw-away account against the local API, injects its session
 * cookie into the browser, then visits each route and reports whether the page
 * rendered live API data, a loading state, or an error.
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9500 + Math.floor(Math.random() * 200);

const email = `walk-${Math.random().toString(36).slice(2, 10)}@desk.test`;
const secret = "walk-pass-1234";

const res = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email, name: "Walkthrough", password: secret }),
});
const setCookies = res.headers.getSetCookie?.() ?? [];
const raw = setCookies.find((c) => c.startsWith("spt_session=")) ?? "";
const token = raw.split(";")[0].split("=")[1];
if (!token) throw new Error("register did not return a session");

const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--no-sandbox",
    `--remote-debugging-port=${port}`,
    "--window-size=1440,1100",
    `--user-data-dir=${process.env.TEMP}/sabay-walk-${port}`,
    "about:blank",
  ],
  { stdio: "ignore" },
);

async function target() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page;
    } catch {
      /* booting */
    }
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
  if (msg.id && pending.has(msg.id)) {
    pending.get(msg.id)(msg.result);
    pending.delete(msg.id);
  }
});
await new Promise((resolve) => ws.addEventListener("open", resolve, { once: true }));

const send = (method, params = {}) => {
  id += 1;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((resolve) => pending.set(id, resolve));
};
const evaluate = async (expression) =>
  (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }))?.result?.value;

await send("Page.enable");
await send("Network.enable");
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });

// 1) the sign-in form must work end to end
await send("Page.navigate", { url: `${APP}/login` });
await sleep(3200);
const submitted = await evaluate(`(() => {
  const inputs = [...document.querySelectorAll("input")];
  const mail = inputs.find((i) => i.type === "email" || i.name === "email");
  const pass = inputs.find((i) => i.type === "password");
  if (!mail || !pass) return "missing-fields";
  const set = (el, v) => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(el, v);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  };
  set(mail, ${JSON.stringify(email)});
  set(pass, ${JSON.stringify(secret)});
  const form = pass.closest("form");
  if (form) { form.requestSubmit(); return "submitted"; }
  return "no-form";
})()`);
await sleep(6500);
const landed = await evaluate("location.pathname");
console.log(`login form: ${submitted} -> ${landed}`);

// 2) every page
const routes = [
  "/dashboard", "/terminal", "/signals", "/my-trades", "/chart-analyzer",
  "/news-signals", "/news", "/alerts", "/backtest", "/subscription", "/settings",
];
for (const route of routes) {
  await send("Page.navigate", { url: APP + route });
  await sleep(2600);
  const info = await evaluate(`(() => {
    const text = document.body.innerText;
    return {
      chars: text.length,
      loading: text.includes("Loading from the desk"),
      unauthorized: text.includes("Sign in to load"),
      apiError: text.includes("The desk API did not answer"),
      mock: text.includes("illustrative") || text.includes("Sample data") || text.includes("(demo)"),
      tables: document.querySelectorAll("table").length,
    };
  })()`);
  const status = info.loading ? "LOADING" : info.apiError ? "API-ERROR" : info.unauthorized ? "UNAUTH" : info.mock ? "MOCK" : "ok";
  console.log(`${route.padEnd(18)} ${status.padEnd(10)} chars=${String(info.chars).padStart(5)} tables=${info.tables}`);
}


// 3) write paths through the UI
async function go(route) {
  await send("Page.navigate", { url: APP + route });
  await sleep(3000);
}
const click = async (text) =>
  evaluate(`(() => {
    const b = [...document.querySelectorAll("button")].find((x) => (x.textContent || "").trim().toLowerCase().includes(${JSON.stringify(text.toLowerCase())}));
    if (!b) return "not-found";
    b.click();
    return "clicked";
  })()`);
const mainText = () => evaluate("(document.querySelector('main') || document.body).innerText");

await go("/alerts");
const alertBefore = (await mainText()).length;
await evaluate(`(() => {
  const i = [...document.querySelectorAll("input")].find((x) => x.inputMode === "decimal");
  if (!i) return false;
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(i, "2450");
  i.dispatchEvent(new Event("input", { bubbles: true }));
  return true;
})()`);
await click("create alert");
await sleep(2800);
const alertText = await mainText();
console.log(`alerts create: ${alertText.includes("2,450") ? "row added" : "no row"} (grew ${alertText.length - alertBefore} chars)`);

await go("/backtest");
await click("run backtest");
await sleep(9000);
const btText = await mainText();
console.log(`backtest run: ${/MAX DRAWDOWN/i.test(btText) ? "metrics shown" : "no metrics"}, trades=${(btText.match(/TRADES[^0-9]*([0-9]+)/i) || [])[1] ?? "?"}`);

await go("/chart-analyzer");
console.log("chart analyzer:", (await mainText()).includes("What happens") ? "form ready" : "missing");

ws.close();
browser.kill();
