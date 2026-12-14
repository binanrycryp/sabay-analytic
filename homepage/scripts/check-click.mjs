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
await new Promise((r) => setTimeout(r, 4000));
const before = await p.evaluate(() => ({
  buttons: [...document.querySelectorAll("button")].map((b) => b.innerText.trim()).filter(Boolean).slice(0, 14),
  hasCard: /ENTRY/.test(document.body.innerText),
}));
console.log("before:", JSON.stringify(before));
const pressed = await p.evaluate(() => {
  const b = [...document.querySelectorAll("button")].find((x) => /^analyze$/i.test(x.innerText.trim()));
  if (!b) return false;
  b.click();
  return true;
});
console.log("pressed analyze:", pressed);
await new Promise((r) => setTimeout(r, 12000));
const after = await p.evaluate(() => {
  const t = document.body.innerText;
  return {
    hasCard: /ENTRY/.test(t),
    dir: (t.match(/\b(LONG|SHORT)\b/) || [])[0] || null,
    snippet: (t.match(/(ENTRY|STOP|TP1)[\s\S]{0,120}/) || [""])[0].replace(/\n/g, " ").slice(0, 160),
  };
});
console.log("after:", JSON.stringify(after));
await p.screenshot({ path: "../shots/term-click.png" });
console.log("errors:", errors.length ? errors.slice(0, 3) : "none");
await b.close();
