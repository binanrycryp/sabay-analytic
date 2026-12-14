import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 900 },
});
const page = await browser.newPage();
const bad = [];
page.on("response", (res) => {
  if (res.status() >= 400) bad.push(`${res.status()} ${res.url().replace(BASE, "").slice(0, 90)}`);
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(5000);
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Trade")?.click());
await sleep(1200);
await page.screenshot({ path: "shots/order-ticket-live.png" });
const ticket = await page.evaluate(() => {
  const input = document.querySelector('input[aria-label$="limit price"]');
  const place = [...document.querySelectorAll("button")].find((b) => /^Place |^No plan/.test(b.textContent || ""));
  return { open: Boolean(input), place: place?.textContent?.trim() ?? null, disabled: place?.disabled ?? null };
});
console.log(JSON.stringify({ bad: [...new Set(bad)], ticket }, null, 1));
await browser.close();
