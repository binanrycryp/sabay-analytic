import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 12000));
const info = await page.evaluate(() => {
  const asides = [...document.querySelectorAll("aside")];
  return { count: asides.length, last: asides.at(-1)?.innerText.replace(/\n+/g, " | ").slice(-700) };
});
console.log(JSON.stringify(info, null, 1));
await browser.close();
