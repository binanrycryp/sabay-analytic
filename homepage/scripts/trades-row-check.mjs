import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ROW = {
  id: "trd_demo",
  symbol: "XAUUSD",
  side: "BUY",
  size: 0.1,
  entry: 3750,
  stop: 3744.1,
  tp1: 3767.3,
  tp2: 3781.9,
  state: "open",
  origin: "terminal",
  r_multiple: null,
  opened_at: Date.now() - 600000,
  closed_at: null,
  exit_price: null,
  note: "limit @ 3750.00 · BUY order · desk read BUY",
};
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 950 },
});
const page = await browser.newPage();
await page.setRequestInterception(true);
page.on("request", (request) => {
  const url = request.url();
  if (request.method() === "GET" && /\/api\/desk\/trades(\?|$)/.test(url)) {
    request.respond({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ ok: true, data: { trades: [ROW], count: 1 } }),
    });
    return;
  }
  request.continue();
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/my-trades`, { waitUntil: "networkidle2" });
await sleep(2500);
const table = await page.evaluate(() => {
  const heads = [...document.querySelectorAll("thead th")].map((th) => th.textContent?.trim());
  const cells = [...document.querySelectorAll("tbody tr td")].map((td) => td.textContent?.trim());
  return { heads, cells, rows: document.querySelectorAll("tbody tr").length };
});
await page.screenshot({ path: "shots/my-trades-row.png", fullPage: true });
console.log(JSON.stringify(table, null, 1));
await browser.close();
