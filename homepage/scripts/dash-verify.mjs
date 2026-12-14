import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 1400 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle2" });
await sleep(5000);
const state = await page.evaluate(() => ({
  signInBanner: document.body.innerText.includes("Sign in to load this page"),
  plan: document.body.innerText.match(/Premium|Free|Plus|Pro/i)?.[0] ?? null,
  expectancy: document.body.innerText.match(/EXPECTANCY\s*\n?\s*([^\n]*)/i)?.[1] ?? null,
}));
await page.screenshot({ path: "shots/final-dashboard.png", fullPage: true });
console.log(JSON.stringify(state));
await browser.close();
