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
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4200);

const read = async () =>
  page.evaluate(() => {
    const holder = document.querySelector("[aria-label='Price chart']");
    return { labels: Number(holder?.dataset.labels ?? 0) };
  });

const out = [];
for (const tf of ["5m", "15m", "1h", "4h"]) {
  const clicked = await page.evaluate((want) => {
    const btn = [...document.querySelectorAll("button")].find((b) => (b.textContent || "").trim().toLowerCase() === want.toLowerCase());
    btn?.click();
    return Boolean(btn);
  }, tf);
  await sleep(3200);
  const el = await page.$("[aria-label='Price chart']");
  await el.screenshot({ path: `shots/labels-tf-${tf}.png` });
  out.push({ tf, clicked, ...(await read()) });
}
console.log(JSON.stringify(out));
await browser.close();
