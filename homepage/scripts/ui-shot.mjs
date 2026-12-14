import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
await page.evaluate(() => {
  const w = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST"));
  [...(w?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes("ETHUSDT"))?.click();
});
await new Promise((r) => setTimeout(r, 4000));
await page.evaluate(() => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === "5m")?.click(); });
await new Promise((r) => setTimeout(r, 7000));
await page.screenshot({ path: "shots/ui-v2.png" });
const overflow = await page.evaluate(() => {
  const row = [...document.querySelectorAll("div")].find((d) => d.className.includes("timeframe") || false);
  const header = document.querySelector("header");
  return { docScroll: document.body.scrollHeight > window.innerHeight + 4, headerOverflow: header ? header.scrollWidth > header.clientWidth + 1 : null };
});
console.log(JSON.stringify({ ...overflow, errors: errors.slice(0, 2) }));
await browser.close();
