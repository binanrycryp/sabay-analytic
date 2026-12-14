import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 1 });
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => {
  await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) });
}, BASE);
await p.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
await new Promise(r => setTimeout(r, 4000));
const m = await p.evaluate(() => {
  const doc = document.documentElement;
  const out = [];
  for (const el of document.querySelectorAll("main *")) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1)) {
      out.push(`${el.tagName}.${String(el.className).slice(0,50)} L=${Math.round(r.left)} R=${Math.round(r.right)}`);
    }
  }
  return { overflowX: doc.scrollWidth - doc.clientWidth, offenders: out.slice(0, 6) };
});
console.log(JSON.stringify(m, null, 2));
await p.screenshot({ path: "../shots/ev-view.png" });
await b.close();
