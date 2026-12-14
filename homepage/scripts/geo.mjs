import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
console.log(JSON.stringify(await page.evaluate(() => {
  const main = document.querySelector("main");
  const child = main?.firstElementChild;
  const footer = document.querySelector("footer");
  const r = (el) => (el ? { top: Math.round(el.getBoundingClientRect().top), bottom: Math.round(el.getBoundingClientRect().bottom), h: Math.round(el.getBoundingClientRect().height) } : null);
  return { main: r(main), child: r(child), footer: r(footer), bodyH: document.body.scrollHeight, vh: window.innerHeight };
})));
await browser.close();
