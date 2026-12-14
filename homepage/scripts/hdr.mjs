import puppeteer from "puppeteer-core";

const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000 });
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => {
  await fetch(`${base}/api/desk/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
  });
}, BASE);
await p.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 6000));
const out = await p.evaluate(() => {
  const text = document.body.innerText;
  return {
    cambodiaLines: (text.match(/[^\n]*Cambodia[^\n]*/g) || []).slice(0, 5),
    clockPatterns: (text.match(/\d{1,2}:\d{2} ?(AM|PM)/g) || []).slice(0, 8),
    calendarBadge: /calendar \d+[smh] ago/.test(text),
  };
});
console.log(JSON.stringify(out, null, 2));
await b.close();
