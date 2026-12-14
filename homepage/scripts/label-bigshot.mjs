/**
 * Renders the chart at 3x so the 6px tail is legible in a screenshot.
 */
import puppeteer from "puppeteer-core";

const BASE = "http://127.0.0.1:3100";
const EMAIL = "sabay@gmail.com";
const PASSWORD = "Sithy123$$";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 900, deviceScaleFactor: 3 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 4 });
await page.type('input[type="password"]', PASSWORD, { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(5000);
const el = await page.$("[aria-label='Price chart']");
await el.screenshot({ path: "shots/labels-3x.png" });
console.log("saved shots/labels-3x.png");
await browser.close();
