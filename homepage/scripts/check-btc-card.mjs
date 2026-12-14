import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, args: ["--hide-scrollbars"] });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 2 });
const errors = [];
p.on("pageerror", (e) => errors.push(String(e)));
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => { await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) }); }, BASE);
await p.goto(`${BASE}/terminal`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 3500));
// pick BTCUSDT from the watchlist
const picked = await p.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((x) => x.innerText.trim().startsWith("BTCUSDT"));
  if (!btn) return false;
  btn.click();
  return true;
});
await new Promise((r) => setTimeout(r, 2500));
const pressed = await p.evaluate(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /^analyze$/i.test(x.innerText.trim()));
  if (!b) return false;
  b.click();
  return true;
});
await new Promise((r) => setTimeout(r, 10000));
const res = await p.evaluate(() => {
  const t = document.body.innerText;
  return { picked: true, hasEntry: /ENTRY/.test(t), long: /\bLONG\b/.test(t), short: /\bSHORT\b/.test(t), snippet: (t.match(/SHORT[\s\S]{0,220}/) || [""])[0].replace(/\n/g, " ") };
});
console.log("picked:", picked, "pressed:", pressed);
console.log(JSON.stringify(res, null, 1).slice(0, 700));
await p.screenshot({ path: "../shots/term-btc.png" });
console.log("errors:", errors.length ? errors.slice(0, 3) : "none");
await b.close();
