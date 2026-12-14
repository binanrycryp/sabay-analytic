import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 1000, deviceScaleFactor: 2 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4000);
const el = null;
const target = el ?? await page.$("aside");
await target.screenshot({ path: "shots/sharp-watchlist-2x.png" });
console.log("ok");
await browser.close();
