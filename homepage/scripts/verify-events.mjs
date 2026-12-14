// Sign in as the demo account, open /news-signals, and report what the page shows.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE ?? "http://127.0.0.1:3100";
const OUT = process.argv[2] ?? "../shots/ev-page.png";

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 2 });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
const login = await page.evaluate(async (base) => {
  const res = await fetch(`${base}/api/desk/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
  });
  return res.status;
}, BASE);
console.log("login:", login);

await page.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 5000));

const report = await page.evaluate(() => {
  const text = document.body.innerText;
  const rows = [...document.querySelectorAll("li")]
    .filter((li) => li.querySelector("button[aria-expanded]"))
    .map((li) => li.innerText.split("\n").slice(0, 6).join(" | "));
  return {
    locked: /is not in your plan/i.test(text),
    hasTitle: /High-impact releases, read before the print/i.test(text),
    hasGmt7: /GMT\+7/.test(text),
    hasNextRead: /Next release read/i.test(text),
    buySellBadges: (text.match(/\b(BUY|SELL|WAIT)\s+\d+%/g) || []).slice(0, 8),
    rowCount: rows.length,
    rows: rows.slice(0, 6),
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
  };
});
console.log(JSON.stringify(report, null, 2));

// expand the first row
const opened = await page.evaluate(() => {
  const b = document.querySelector("li button[aria-expanded]");
  if (!b) return false;
  b.click();
  return true;
});
await new Promise((r) => setTimeout(r, 800));
if (opened) {
  const detail = await page.evaluate(() => {
    const text = document.body.innerText;
    return {
      hasForecast: /FORECAST/i.test(text),
      hasCambodiaLine: /Cambodia · .*UTC · touches/i.test(text),
      sample: (text.match(/FORECAST[\s\S]{0,260}/) || [""])[0].slice(0, 240),
    };
  });
  console.log("detail:", JSON.stringify(detail, null, 2));
}

await page.screenshot({ path: OUT, fullPage: true });
console.log(`wrote ${OUT}`);
console.log("errors:", errors.length ? errors.slice(0, 4) : "none");
await browser.close();
