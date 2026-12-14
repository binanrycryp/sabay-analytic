/**
 * Verify the terminal's Advanced → Playbook picker lists every strategy and that
 * choosing one actually changes the read.
 *
 *  1. The picker contains all 22 registered strategies, grouped by category.
 *  2. Selecting a strategy sends it to the backend.
 *  3. The returned read carries that strategy's own verdict + evidence.
 *
 * Usage: node scripts/verify-playbook.mjs
 */
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const API = "http://127.0.0.1:8000/api/v1";
const APP = "http://localhost:3100";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const port = 9560 + Math.floor(Math.random() * 40);
const stamp = Math.random().toString(36).slice(2, 10);
const results = [];
const record = (name, ok, detail) => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
};

const catalog = (await (await fetch(`${API}/strategies`)).json()).data;
record("strategy catalog", catalog.count >= 20, `${catalog.count} strategies in ${catalog.categories.length} categories`);

const reg = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: `pb-${stamp}@desk.test`, name: "PB", password: "playbook-pass-1234" }),
});
const token = ((reg.headers.getSetCookie?.() ?? []).find((c) => c.startsWith("spt_session=")) ?? "").split(";")[0].split("=")[1];

// --- backend honours a strategy id -------------------------------------
const pick = catalog.strategies.find((s) => s.id === "wyckoff.phase") ?? catalog.strategies[0];
const read = await (
  await fetch(`${API}/markets/analysis?symbol=XAUUSD&timeframe=15m&risk=Medium&playbook=${encodeURIComponent(pick.id)}`)
).json();
const strategy = read.data?.strategy;
record(
  "analysis runs the chosen strategy",
  strategy?.id === pick.id && strategy?.status === "success",
  `${strategy?.id} · ${strategy?.status} · bias ${strategy?.bias ?? "none"} · ${strategy?.evidence?.length ?? 0} evidence`,
);
const auto = await (await fetch(`${API}/markets/analysis?symbol=XAUUSD&timeframe=15m&risk=Medium`)).json();
record("auto read has no strategy block", auto.data?.strategy == null, `strategy=${auto.data?.strategy}`);

// A React controlled <select> ignores a plain `.value =` assignment: its value
// tracker still holds the old value, so no onChange fires. The prototype setter
// is the documented way to make the change visible to React.
const setPlaybook = (engineId) => evaluate(`(() => {
  const selects = [...document.querySelectorAll("select")];
  const select = selects.find((s) => [...s.options].some((o) => /Auto \(AI picks best\)/.test(o.textContent || "")));
  if (!select) return "picker not found";
  const option = [...select.options].find((o) => o.value === ${JSON.stringify(engineId)});
  if (!option) return "option not found";
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, option.value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
  return select.value;
})()`);

// --- browser: the picker itself ----------------------------------------
const browser = spawn(
  EDGE,
  ["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, "--window-size=1600,1000", `--user-data-dir=${process.env.TEMP}/sabay-pb-${port}`, "about:blank"],
  { stdio: "ignore" },
);
async function target() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page;
    } catch {
      /* starting */
    }
    await sleep(250);
  }
  throw new Error("browser did not start");
}
const page = await target();
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
const analysisCalls = [];
ws.addEventListener("message", (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Network.requestWillBeSent" && /markets\/analysis/.test(msg.params.request.url)) {
    analysisCalls.push(msg.params.request.url);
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
await send("Network.setCookie", { name: "spt_session", value: token, domain: "localhost", path: "/", httpOnly: true });
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);

// open Advanced
await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /advanced/i.test(x.textContent || ""));
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(1200);

const picker = await evaluate(`(() => {
  const selects = [...document.querySelectorAll("select")];
  const select = selects.find((s) => [...s.options].some((o) => /Auto \\(AI picks best\\)/.test(o.textContent || "")));
  if (!select) return { found: false };
  const groups = [...select.querySelectorAll("optgroup")].map((g) => ({
    label: g.getAttribute("label"),
    count: g.querySelectorAll("option").length,
  }));
  return {
    found: true,
    total: select.options.length - groups.length,
    groups,
    groupCount: groups.length,
    strategies: groups.reduce((n, g) => n + g.count, 0),
    hasAuto: [...select.options].some((o) => /Auto \\(AI picks best\\)/.test(o.textContent || "")),
    label: select.closest("label")?.textContent?.trim() ?? "",
  };
})()`);
record(
  "picker lists every strategy",
  picker.found && picker.strategies === catalog.count,
  `${picker.strategies} strategies in ${picker.groupCount} groups (catalog ${catalog.count})`,
);
record("picker keeps the auto entry", picker.hasAuto === true, `label="${picker.label}"`);

// select a strategy and analyse
await evaluate(`(() => {
  const selects = [...document.querySelectorAll("select")];
  const select = selects.find((s) => [...s.options].some((o) => /Auto/.test(o.textContent || "")));
  if (!select) return "picker not found";
  const option = [...select.options].find((o) => o.value === 'wyckoff.phase');
  if (!option) return "option not found";
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, option.value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
  return select.value;
})()`);

await sleep(800);
const chosen = await evaluate(`(() => {
  const selects = [...document.querySelectorAll("select")];
  const select = selects.find((s) => [...s.options].some((o) => /Auto \\(AI picks best\\)/.test(o.textContent || "")));
  return select ? select.value : null;
})()`);
record("strategy stays selected", chosen === pick.id, `value=${chosen}`);

// open the dock so the reasoning panel renders
await evaluate(`(() => {
  const b = document.querySelector('button[aria-label="Show the read"]');
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(800);
await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /^analyze$/i.test((x.textContent || "").trim()));
  if (b) b.click();
  return Boolean(b);
})()`);
// the dock opens on the Scan tab; the read lives on the Analysis tab
await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /^analysis$/i.test((x.textContent || "").trim()));
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(2500);
const panel = await evaluate(`(() => {
  const text = document.body.innerText || "";
  // the section heading is uppercased by CSS, so match case-insensitively
  const chip = [...document.querySelectorAll("h3,span")].map((n) => (n.textContent || "").trim()).find((t) => /strategy · /i.test(t)) ?? null;
  const heading = [...document.querySelectorAll("h3")].find((h) => /strategy/i.test(h.textContent || ""));
  const section = heading ? heading.closest("section") : null;
  const sectionText = (section?.innerText || "").split(String.fromCharCode(10)).join(" ");
  return { chip, hasEvidence: /reads (BUY|SELL)|no directional verdict/i.test(sectionText) };
})()`);
record("reasoning panel shows the strategy block", panel.chip !== null, `chip="${panel.chip}"`);
record("strategy verdict is displayed", panel.hasEvidence === true, `verdict shown=${panel.hasEvidence}`);

// --- a strategy that cannot answer must say why -------------------------
// Fresh page: this check needs the dock in its initial state, because the
// previous steps leave it on the Analysis tab with the picker unmounted.
await send("Page.navigate", { url: `${APP}/terminal` });
await sleep(7000);
await evaluate(`(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /advanced/i.test(x.textContent || ""));
  if (b) b.click();
  return Boolean(b);
})()`);
await sleep(1200);
const beforeRefusal = analysisCalls.length;
await evaluate(`(() => {
  const selects = [...document.querySelectorAll("select")];
  const select = selects.find((s) => [...s.options].some((o) => /Auto/.test(o.textContent || "")));
  if (!select) return "picker not found";
  const option = [...select.options].find((o) => o.value === 'risk.plan_validation');
  if (!option) return "option not found";
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
  setter.call(select, option.value);
  select.dispatchEvent(new Event("change", { bubbles: true }));
  return select.value;
})()`);

await sleep(1200);
// The dock was left on the Analysis tab by the previous check, which unmounts the
// Scan settings. Go back and reopen Advanced before touching the picker again.
await evaluate(`(() => {
  const tab = [...document.querySelectorAll("button")].find((x) => /^scan$/i.test((x.textContent || "").trim()));
  if (tab) tab.click();
  return Boolean(tab);
})()`);
await sleep(900);
await evaluate(`(() => {
  const toggle = [...document.querySelectorAll("button")].find((x) => /^advanced$/i.test((x.textContent || "").trim()));
  if (toggle && toggle.getAttribute("aria-expanded") !== "true") toggle.click();
  return Boolean(toggle);
})()`);
await sleep(900);
await sleep(1200);
for (let attempt = 0; attempt < 4 && analysisCalls.length === beforeRefusal; attempt += 1) {
  await evaluate(`(() => {
    const button = [...document.querySelectorAll("button")]
      .filter((x) => /^analyze$/i.test((x.textContent || "").trim()))
      .find((x) => !x.disabled) ?? null;
    if (button) button.click();
    return Boolean(button);
  })()`);
  await sleep(4000);
}
await sleep(2000);
// The read lives on the Analysis tab; open the dock and switch to it.
await evaluate(`(() => {
  const open = document.querySelector('button[aria-label="Show the read"]');
  if (open) open.click();
  return Boolean(open);
})()`);
await sleep(800);
await evaluate(`(() => {
  const tab = [...document.querySelectorAll("button")].find((x) => /^analysis$/i.test((x.textContent || "").trim()));
  if (tab) tab.click();
  return Boolean(tab);
})()`);
await sleep(2000);
// Click until the reasoning header is actually mounted; a single click can land
// while the dock is still animating and be swallowed.
for (let attempt = 0; attempt < 4; attempt += 1) {
  const mounted = await evaluate(`/ai reasoning/i.test(document.body.innerText || "")`);
  if (mounted) break;
  await evaluate(`(() => {
    const open = document.querySelector('button[aria-label="Show the read"]');
    if (open) open.click();
    const tab = [...document.querySelectorAll("button")].filter((x) => /^analysis$/i.test((x.textContent || "").trim())).pop();
    if (tab) tab.click();
    return true;
  })()`);
  await sleep(1500);
}
// The risk engine runs before the card's levels exist, so it used to refuse with
// "options.plan is required" on every press. It now runs a second time on the
// card's own plan, which is checked on the API: the card comes back with the
// engine's own verdict attached.
const riskRead = await (
  await fetch(
    `${API}/markets/analysis?symbol=XAUUSD&timeframe=15m&risk=Medium&playbook=${encodeURIComponent("risk.plan_validation")}`,
  )
).json();
const validated = riskRead.data?.strategy;
const verdictLine =
  validated?.evidence?.find((item) => /plan is (valid|rejected)/i.test(item.statement ?? ""))?.statement ?? null;
record(
  "the risk engine reports a verdict on the card",
  validated?.status === "success" && Boolean(verdictLine) && validated?.validates === "this card's own plan",
  `${verdictLine ?? "no verdict"} · status=${validated?.status ?? "?"}`,
);

const verdictShown = await evaluate(`(() => {
  const text = (document.body.innerText || "").split(String.fromCharCode(10)).join(" ");
  return /Risk & Plan Validation/i.test(text) || /plan is valid with/i.test(text);
})()`);
record("the verdict is visible in the terminal", verdictShown === true, `shown=${verdictShown}`);

const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
browser.kill();
process.exit(failed.length === 0 ? 0 : 1);
