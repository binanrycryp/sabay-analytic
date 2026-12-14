import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const m = await page.evaluate(() => {
  const panel = [...document.querySelectorAll("div")].find((d) => d.className.includes("calc(100dvh-196px)"));
  const box = panel?.getBoundingClientRect();
  const asides = [...document.querySelectorAll("aside")];
  return {
    panelBottom: box ? Math.round(box.bottom) : null,
    viewport: window.innerHeight,
    docScroll: document.body.scrollHeight > window.innerHeight + 4,
    sides: asides.map((a) => ({ h: Math.round(a.getBoundingClientRect().height), overflow: a.scrollHeight > a.clientHeight + 2 })),
  };
});
console.log(JSON.stringify(m));
await page.screenshot({ path: "shots/shell-terminal-v2.png" });
await browser.close();
