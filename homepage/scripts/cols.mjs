import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
console.log(JSON.stringify(await page.evaluate(() => {
  const main = document.querySelector("main");
  const column = main.parentElement;
  const kids = [...column.children].map((el) => ({
    tag: el.tagName.toLowerCase(),
    cls: (el.className || "").toString().slice(0, 40),
    top: Math.round(el.getBoundingClientRect().top),
    bottom: Math.round(el.getBoundingClientRect().bottom),
    h: Math.round(el.getBoundingClientRect().height),
  }));
  const cs = getComputedStyle(column);
  return { column: { h: Math.round(column.getBoundingClientRect().height), display: cs.display, height: cs.height }, kids };
}), null, 1));
await browser.close();
