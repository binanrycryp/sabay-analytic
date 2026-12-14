import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
});
const page = await browser.newPage();

const probe = () => {
  const de = document.documentElement;
  const out = {
    pageOverflow: de.scrollWidth - window.innerWidth,
    clipped: [],
  };
  for (const el of document.querySelectorAll("body *")) {
    const cs = getComputedStyle(el);
    if (cs.overflow === "auto" || cs.overflowX === "auto" || cs.overflow === "scroll") continue;
    const text = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join(" ").trim();
    if (!text) continue;
    if (el.scrollWidth > el.clientWidth + 2 && el.clientWidth > 0) {
      out.clipped.push({
        text: text.slice(0, 40),
        tag: el.tagName.toLowerCase(),
        cls: (el.className || "").toString().slice(0, 70),
        scrollW: el.scrollWidth,
        clientW: el.clientWidth,
      });
    }
  }
  out.clipped = out.clipped.slice(0, 8);
  return out;
};

const widths = [1440, 1280, 1024, 390];
const routes = ["/", "/pricing", "/login"];
const results = {};

await page.setViewport({ width: 1440, height: 950 });
for (const w of widths) {
  await page.setViewport({ width: w, height: 950 });
  for (const r of routes) {
    await page.goto(BASE + r, { waitUntil: "networkidle2" });
    await sleep(1500);
    results[`${r}@${w}`] = await page.evaluate(probe);
  }
}

await page.setViewport({ width: 1440, height: 950 });
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);

const appRoutes = ["/dashboard", "/terminal", "/signals", "/news", "/my-trades", "/backtest", "/chart-analyzer", "/alerts", "/settings", "/subscription"];
for (const w of [1440, 1280, 1024]) {
  await page.setViewport({ width: w, height: 950 });
  for (const r of appRoutes) {
    await page.goto(BASE + r, { waitUntil: "networkidle2" });
    await sleep(2000);
    results[`${r}@${w}`] = await page.evaluate(probe);
  }
}

console.log(JSON.stringify(results, null, 1));
await browser.close();
