import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const net = [];
page.on("requestfinished", (r) => { if (r.url().includes("/markets/candles")) net.push(Date.now()); });
const errors = []; page.on("pageerror", (e) => errors.push(String(e)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 6000));

// does the chart keep the user's zoom? zoom in via wheel on the plot, note the range, wait 12s, re-read
const rangeBefore = await page.evaluate(() => {
  const canvas = document.querySelector("canvas");
  if (!canvas) return null;
  const box = canvas.getBoundingClientRect();
  canvas.dispatchEvent(new WheelEvent("wheel", { deltaY: -240, clientX: box.x + box.width * 0.6, clientY: box.y + box.height / 2, bubbles: true }));
  return true;
});
await new Promise((r) => setTimeout(r, 1200));
const zoomed = await page.evaluate(() => document.querySelector("canvas")?.getBoundingClientRect().width ?? 0);
await new Promise((r) => setTimeout(r, 12000));
console.log("wheel applied:", rangeBefore, "| canvas stable:", zoomed > 0, "| candle requests:", net.length, "| errors:", errors.slice(0, 2));
console.log("status chips:", await page.evaluate(() => [...document.querySelectorAll("span")].map((s) => s.textContent).filter((t) => /^(LIVE|DELAYED|STALE)|bars (live|delayed|stale)/i.test(t ?? "")).slice(0, 5)));
await browser.close();
