// End-to-end check of the SMDI chart on the real terminal page.
// Usage: node scripts/verify-chart.mjs <session-token> <symbolKey e.g. BTCUSDT|XAUUSD>
import puppeteer from "puppeteer-core";

const token = process.argv[2];
const wanted = (process.argv[3] || "BTCUSDT").toUpperCase();

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1440, height: 980, deviceScaleFactor: 2 });
const errors = [];
page.on("console", (m) => {
  if (m.type() === "error") errors.push(m.text());
});
page.on("pageerror", (e) => errors.push(String(e)));

await browser.setCookie({ name: "spt_session", value: token, domain: "localhost", path: "/" });
await page.goto("http://localhost:3100/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 2000));

const clicked = await page.evaluate((sym) => {
  // The watchlist (not the top ticker) selects the chart symbol.
  const buttons = [
    ...document.querySelectorAll("button.deck-heat"),
    ...document.querySelectorAll("aside button"),
  ];
  const target = buttons.find((b) => (b.textContent || "").includes(sym));
  if (!target) return null;
  const box = target.getBoundingClientRect();
  target.click();
  return { text: (target.textContent || "").replace(/\s+/g, " ").slice(0, 40), box: [Math.round(box.x), Math.round(box.y)] };
}, wanted);

await new Promise((r) => setTimeout(r, 6000));

const state = await page.evaluate(() => {
  const text = document.body.innerText;
  const around = text.split("\n").find((l) => /·\s*(CLOSE|close)/i.test(l)) ?? "";
  const chips = [...new Set(
    [...document.querySelectorAll("span")]
      .map((s) => (s.textContent || "").trim())
      .filter((t) => /binance|yahoo|legacy|live|partial|delayed|stale|offline|blocked|no provider|gap/i.test(t) && t.length < 42),
  )];
  const footer = text.split("\n").find((l) => /Scroll to zoom|Entry dashed/.test(l)) ?? "";
  return { header: around, chips, footer, canvas: document.querySelectorAll("canvas").length };
});

console.log(JSON.stringify({ clicked, wanted, state, errors: errors.slice(0, 6) }, null, 2));
await page.screenshot({ path: `shots/smdi-${wanted.toLowerCase()}.png` });
await browser.close();
