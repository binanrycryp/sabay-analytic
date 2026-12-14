import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 950, deviceScaleFactor: 3 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/`, { waitUntil: "networkidle2" });
await sleep(2200);
const el = await page.$('header a[aria-label]');
await el.screenshot({ path: "shots/brand-mark-3x.png" });
const box = await el.boundingBox();
console.log(JSON.stringify(box));
await browser.close();
