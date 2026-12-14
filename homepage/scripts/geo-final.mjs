import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
const geo = await page.evaluate(() => {
  const chart = document.querySelector('[aria-label="Price chart"]')?.getBoundingClientRect();
  const dock = document.querySelector("section")?.getBoundingClientRect();
  const rail = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("LLM reasoning"))
    ?? [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("REASONING"));
  const railBox = rail?.getBoundingClientRect();
  const side = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST") || a.innerText.includes("Market"));
  const sideBox = side?.getBoundingClientRect();
  const clipped = [...document.querySelectorAll("aside, section")].filter((el) => el.scrollHeight > el.clientHeight + 3)
    .map((el) => (el.innerText.split("\n")[0] ?? "").slice(0, 24));
  return {
    chart: chart ? { h: Math.round(chart.height), bottom: Math.round(chart.bottom) } : null,
    dock: dock ? { top: Math.round(dock.top), h: Math.round(dock.height) } : null,
    rail: railBox ? { h: Math.round(railBox.height), bottom: Math.round(railBox.bottom) } : null,
    side: sideBox ? { bottom: Math.round(sideBox.bottom) } : null,
    viewport: window.innerHeight,
    scrollContainers: clipped.slice(0, 4),
  };
});
console.log(JSON.stringify({ ...geo, errors: errors.slice(0, 2) }));
await browser.close();
