import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, args: ["--hide-scrollbars"] });
const p = await b.newPage();
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => {
  await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) });
}, BASE);
for (const [w, h] of [[1600,1000],[1280,900],[1024,850],[820,900]]) {
  await p.setViewport({ width: w, height: h });
  await p.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
  await new Promise(r => setTimeout(r, 3000));
  const res = await p.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    rows: [...document.querySelectorAll("li button[aria-expanded]")].length,
    badges: (document.body.innerText.match(/\b(BUY|SELL|WAIT) \d+%/g) || []).length,
  }));
  console.log(w, JSON.stringify(res));
}
await b.close();
