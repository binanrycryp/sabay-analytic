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
const out = {};

// marketing home
await page.goto(`${BASE}/`, { waitUntil: "networkidle2" });
await sleep(2500);
out.homeTitle = await page.title();
out.homeHeader = await page.evaluate(() => {
  const a = document.querySelector('header a[aria-label]');
  return { label: a?.getAttribute("aria-label"), text: a?.textContent?.trim() };
});
await page.screenshot({ path: "shots/brand-home.png" });

// login
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await sleep(1500);
out.loginTitle = await page.title();
await page.screenshot({ path: "shots/brand-login.png" });

// sign in, then dashboard
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([
  page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}),
  page.click('button[type="submit"]'),
]);
await sleep(1500);
await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle2" });
await sleep(3000);
out.dashboardTitle = await page.title();
out.sidebar = await page.evaluate(() => {
  const aside = document.querySelector("aside");
  const link = aside?.querySelector('a[href="/"]');
  return link?.textContent?.replace(/\s+/g, " ").trim();
});
await page.screenshot({ path: "shots/brand-dashboard.png" });
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(3000);
await page.screenshot({ path: "shots/brand-terminal.png" });

console.log(JSON.stringify(out, null, 1));
await browser.close();
