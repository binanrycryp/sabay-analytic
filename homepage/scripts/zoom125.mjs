import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000, deviceScaleFactor: 1.25 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 8000));
const box = await page.evaluate(() => {
  const panel = [...document.querySelectorAll("div")].find((d) => d.className.includes("rounded-xl border border-[#16170f]/15"));
  const r = panel?.getBoundingClientRect();
  return { h: r ? Math.round(r.height) : null, docScroll: document.body.scrollHeight > window.innerHeight + 4 };
});
console.log(JSON.stringify({ ...box, errors: errors.slice(0, 2) }));
await page.screenshot({ path: "shots/clear-terminal-125.png" });
await browser.close();
