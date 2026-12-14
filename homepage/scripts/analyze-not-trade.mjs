import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 950 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4000);
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Analyze")?.click());
await sleep(9000);
await page.goto(`${BASE}/my-trades`, { waitUntil: "networkidle2" });
await sleep(2500);
const book = await page.evaluate(() => ({
  title: document.querySelector("h1")?.textContent,
  rows: document.querySelectorAll("tbody tr").length,
  empty: [...document.querySelectorAll("p")].map((p) => p.textContent?.trim()).find((t) => t && /No trades recorded/.test(t)) ?? null,
}));
await page.screenshot({ path: "shots/my-trades-after-analyze.png", fullPage: true });
await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle2" });
await sleep(2500);
const dash = await page.evaluate(() => {
  const heads = [...document.querySelectorAll("h2")].map((h) => h.textContent?.trim());
  const emptyTrade = [...document.querySelectorAll("p")].map((p) => p.textContent?.trim()).find((t) => t && /No trades yet/.test(t)) ?? null;
  return { heads, emptyTrade };
});
await page.screenshot({ path: "shots/dashboard-book.png", fullPage: true });
console.log(JSON.stringify({ book, dash }, null, 1));
await browser.close();
