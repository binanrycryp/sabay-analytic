import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const report = await page.evaluate(() => {
  const dock = [...document.querySelectorAll("div")].find((d) => d.className.includes("bottom-[64px]"));
  const canvas = document.querySelector("canvas");
  const aside = [...document.querySelectorAll("aside")].at(-1);
  const panel = aside?.getBoundingClientRect();
  const dockBox = dock?.getBoundingClientRect();
  const axisTop = canvas ? canvas.getBoundingClientRect().bottom : null;
  return {
    dockBottom: dockBox ? Math.round(dockBox.bottom) : null,
    dockGapToChartBottom: dockBox && axisTop ? Math.round(axisTop - dockBox.bottom) : null,
    panelFits: aside ? aside.scrollHeight <= aside.clientHeight + 2 : null,
    panelHeight: panel ? Math.round(panel.height) : null,
    bodyScroll: document.body.scrollHeight > window.innerHeight + 4,
    innerWidth: window.innerWidth,
    panelRight: panel ? Math.round(panel.right) : null,
  };
});
console.log(JSON.stringify(report));
await browser.close();
