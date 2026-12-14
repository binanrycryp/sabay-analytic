// Check the SMDI status surfaces on authed pages: /dashboard and /market-analysis.
// Usage: node scripts/verify-status.mjs <session-token>
import puppeteer from "puppeteer-core";

const token = process.argv[2];
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});

const report = {};
for (const slug of ["dashboard", "terminal"]) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 980, deviceScaleFactor: 2 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  // puppeteer-core 24 requires `url` (or domain+path+expires) on every cookie
  await browser.setCookie({ name: "spt_session", value: token, url: "http://localhost:3100/" });
  await page.goto(`http://localhost:3100/${slug}`, { waitUntil: "networkidle2", timeout: 60000 });
  await new Promise((r) => setTimeout(r, 5000));

  const data = await page.evaluate(() => {
    const chips = [...new Set(
      [...document.querySelectorAll("span")]
        .map((s) => (s.textContent || "").trim())
        .filter((t) => /binance|yahoo|legacy|no bars|live|partial|delayed|stale|offline|not configured|unavailable/i.test(t) && t.length < 46),
    )];
    const doc = document.documentElement;
    return { chips: chips.slice(0, 16), overflowX: doc.scrollWidth - doc.clientWidth };
  });
  report[slug] = { ...data, errors: errors.slice(0, 4) };
  await page.screenshot({ path: `shots/status-${slug}.png` });
  await page.close();
}

console.log(JSON.stringify(report, null, 2));
await browser.close();
