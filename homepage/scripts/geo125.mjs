import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000, deviceScaleFactor: 1.25 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 8000));
console.log(JSON.stringify(await page.evaluate(() => {
  const watch = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST"));
  const note = watch ? [...watch.querySelectorAll("p")].find((p) => p.innerText.startsWith("Live feed")) : null;
  const panel = watch?.closest("div.flex.min-h-0");
  const dock = [...document.querySelectorAll("div")].find((d) => d.className.includes("bottom-[88px]"));
  const canvas = document.querySelector("canvas");
  return {
    noteBottom: note ? Math.round(note.getBoundingClientRect().bottom) : null,
    panelBottom: panel ? Math.round(panel.getBoundingClientRect().bottom) : null,
    dockBottom: dock ? Math.round(dock.getBoundingClientRect().bottom) : null,
    chartBottom: canvas ? Math.round(canvas.getBoundingClientRect().bottom) : null,
    statusLines: (() => { const s = document.querySelector("div.whitespace-nowrap"); return s ? Math.round(s.getBoundingClientRect().height) : null; })(),
  };
})));
await browser.close();
