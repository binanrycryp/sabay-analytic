import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 1000 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/`, { waitUntil: "networkidle2" });
await sleep(2500);
await page.screenshot({ path: "shots/type-home-full.png", fullPage: true });
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await sleep(1500);
await page.screenshot({ path: "shots/type-login-full.png", fullPage: true });
console.log("ok");
await browser.close();
