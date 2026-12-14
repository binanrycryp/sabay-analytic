// Does a release that enters the window get its read without a manual refresh?
import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000 });
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => {
  await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) });
}, BASE);
await p.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });

const snap = () =>
  p.evaluate(() => ({
    badges: (document.body.innerText.match(/\b(BUY|SELL|WAIT) \d+%/g) || []).length,
    reading: /reading…|the desk is reading/i.test(document.body.innerText),
    clockBadge: (document.body.innerText.match(/\d{1,2}:\d{2}:\d{2} (AM|PM) Cambodia/) || [])[0] || null,
  }));

for (const wait of [3, 8, 15]) {
  await new Promise((r) => setTimeout(r, wait * 1000));
  console.log(`t+${wait}s`, JSON.stringify(await snap()));
}
await p.screenshot({ path: "../shots/rt-final.png" });
await b.close();
