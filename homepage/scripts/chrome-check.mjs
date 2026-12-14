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

const ROUTES = ["/dashboard", "/terminal", "/signals", "/news", "/my-trades", "/backtest", "/chart-analyzer", "/alerts", "/settings", "/subscription"];
const found = [];
for (const route of ROUTES) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(1400);
  const hits = await page.evaluate(() => {
    const needles = ["Search desk", "tape live", "polled", "not configured", "Signals left", "AI credits"];
    const text = document.body.innerText;
    return needles.filter((n) => text.includes(n));
  });
  found.push({ route, hits });
}
await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle2" });
await sleep(1500);
await page.screenshot({ path: "shots/chrome-clean-dashboard.png" });
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(2500);
await page.screenshot({ path: "shots/chrome-clean-terminal.png" });
console.log(JSON.stringify(found, null, 1));
await browser.close();
