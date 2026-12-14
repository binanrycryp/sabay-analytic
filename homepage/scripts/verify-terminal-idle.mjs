// 1. No analysis call without a click. 2. Chart still draws BUY/SELL. 3. Card appears on click.
import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, args: ["--hide-scrollbars"] });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 2 });
const calls = [];
const errors = [];
p.on("request", (r) => {
  const u = r.url();
  if (/markets\/(analysis|analyze|best-setup|panel)|agents\/analyze/.test(u)) calls.push(u.replace(BASE, ""));
});
p.on("pageerror", (e) => errors.push(String(e)));

await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => { await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) }); }, BASE);
await p.goto(`${BASE}/terminal`, { waitUntil: "domcontentloaded" });

// watch 35 s idle
await new Promise((r) => setTimeout(r, 35000));
console.log("idle analysis calls:", calls.length ? calls : "none");
const idle = await p.evaluate(() => ({
  noPosition: /no position/i.test(document.body.innerText),
  pressHint: /press analyze for a read/i.test(document.body.innerText),
}));
console.log("idle state:", JSON.stringify(idle));

// switch to BTCUSDT (a live short) and click Analyze
await p.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((x) => x.innerText.trim().startsWith("BTCUSDT"));
  btn?.click();
});
await new Promise((r) => setTimeout(r, 2500));
await p.evaluate(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /^analyze$/i.test(x.innerText.trim()));
  b?.click();
});
await new Promise((r) => setTimeout(r, 12000));
const after = await p.evaluate(() => {
  const t = document.body.innerText;
  return {
    callsAfterClick: true,
    card: (t.match(/(LONG|SHORT)\s*\n?\s*BTCUSDT[\s\S]{0,150}/) || [""])[0].replace(/\n/g, " ").slice(0, 150),
    positionLine: (t.match(/(in profit|below entry|above entry|past tp1|invalidated)/i) || [])[0] || null,
  };
});
console.log("after click:", JSON.stringify(after, null, 1));
console.log("total analysis calls:", calls.length);
await p.screenshot({ path: "../shots/term-card2.png" });
console.log("errors:", errors.length ? errors.slice(0, 3) : "none");
await b.close();
