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
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 400)));
page.on("console", (m) => {
  if (m.type() === "error") errors.push("console: " + m.text().slice(0, 400));
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/my-trades`, { waitUntil: "networkidle2" });
await sleep(2500);
const info = await page.evaluate(() => ({
  title: document.querySelector("h1")?.textContent,
  rows: document.querySelectorAll("tbody tr").length,
  empty: [...document.querySelectorAll("p")].map((p) => p.textContent?.trim()).filter((t) => t && /No trades|No journal|recorded/i.test(t)),
  bodyText: document.body.innerText.slice(0, 700),
}));
await page.screenshot({ path: "shots/my-trades-before.png", fullPage: true });
console.log(JSON.stringify({ ...info, errors }, null, 1));
await browser.close();
