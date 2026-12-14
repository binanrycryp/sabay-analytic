import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
await page.evaluate(() => {
  const watch = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST"));
  [...(watch?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes("ETHUSDT"))?.click();
});
await new Promise((r) => setTimeout(r, 5000));
await page.evaluate(() => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === "5m")?.click(); });
await new Promise((r) => setTimeout(r, 7000));
// collapse the floating card so nothing covers the plot
await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((el) => el.getAttribute("aria-label") === "Collapse"); b?.click(); });
await new Promise((r) => setTimeout(r, 1200));
await page.screenshot({ path: "shots/markers-clear.png" });
const canvasCount = await page.evaluate(() => document.querySelectorAll("canvas").length);
console.log("saved, canvases:", canvasCount);
await browser.close();
