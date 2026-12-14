import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 100)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 5000));
await page.evaluate(() => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === "5m")?.click(); });
await new Promise((r) => setTimeout(r, 4000));
await page.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 22000));
await page.screenshot({ path: "shots/ui-v3.png" });
const geo = await page.evaluate(() => {
  const dock = document.querySelector("section");
  const stage = document.querySelectorAll("div");
  const chart = document.querySelector('[aria-label="Price chart"]');
  const bar = [...document.querySelectorAll("section > div")][0];
  return {
    dockH: dock?.getBoundingClientRect().height ?? null,
    chartBottom: chart ? Math.round(chart.getBoundingClientRect().bottom) : null,
    dockTop: dock ? Math.round(dock.getBoundingClientRect().top) : null,
    barText: (bar?.innerText ?? "").slice(0, 90).replace(/\n/g, " | "),
  };
});
console.log(JSON.stringify({ ...geo, errors: errors.slice(0, 2) }));
await browser.close();
