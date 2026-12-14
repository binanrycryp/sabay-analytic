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

function collect() {
  const sizes = {};
  const samples = [];
  for (const el of document.querySelectorAll("body *")) {
    const text = [...el.childNodes]
      .filter((n) => n.nodeType === 3)
      .map((n) => n.textContent.trim())
      .join(" ")
      .trim();
    if (!text || text.length < 2) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === "hidden" || cs.display === "none" || parseFloat(cs.opacity) === 0) continue;
    const fs = Math.round(parseFloat(cs.fontSize) * 10) / 10;
    sizes[fs] = (sizes[fs] || 0) + 1;
    if (fs < 11 && samples.length < 40) {
      samples.push({ fs, text: text.slice(0, 60), tag: el.tagName.toLowerCase(), cls: (el.className || "").toString().slice(0, 90) });
    }
  }
  return { sizes, samples };
}

const out = {};
const routes = ["/", "/pricing", "/about", "/features", "/login"];
for (const r of routes) {
  await page.goto(BASE + r, { waitUntil: "networkidle2" });
  await sleep(1600);
  out[r] = await page.evaluate(collect);
}
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
for (const r of ["/dashboard", "/terminal", "/my-trades", "/signals", "/news", "/settings", "/subscription", "/backtest", "/chart-analyzer", "/alerts"]) {
  await page.goto(BASE + r, { waitUntil: "networkidle2" });
  await sleep(2200);
  out[r] = await page.evaluate(collect);
}
console.log(JSON.stringify(out, null, 1));
await browser.close();
