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
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.waitForSelector('input[type="email"]');
await sleep(400);
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 5 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 5 });
await page.click('button[type="submit"]');
await sleep(3500);
const out = [];
for (const [name, route] of [["dashboard","/dashboard"],["terminal","/terminal"],["signals","/signals"],["my-trades","/my-trades"],["news","/news"],["settings","/settings"],["subscription","/subscription"],["backtest","/backtest"],["chart-analyzer","/chart-analyzer"],["alerts","/alerts"],["admin","/admin"]]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(3200);
  const info = await page.evaluate(() => {
    const sizes = {};
    let min = 99, minText = "";
    for (const el of document.querySelectorAll("body *")) {
      const t = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(" ").trim();
      if (!t || t.length < 2) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === "hidden" || cs.display === "none") continue;
      const fs = Math.round(parseFloat(cs.fontSize) * 10) / 10;
      sizes[fs] = (sizes[fs] || 0) + 1;
      if (fs < min) { min = fs; minText = t.slice(0, 30); }
    }
    return {
      banner: document.body.innerText.includes("Sign in to load this page"),
      under11: Object.entries(sizes).filter(([f]) => parseFloat(f) < 11).reduce((a, [, c]) => a + c, 0),
      min, minText,
    };
  });
  await page.screenshot({ path: `shots/final-${name}.png` });
  out.push({ name, ...info });
}
console.table(out);
await browser.close();
