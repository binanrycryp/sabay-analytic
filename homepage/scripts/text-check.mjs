import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000, deviceScaleFactor: 1 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 8000));
const out = await page.evaluate(() => {
  const label = [...document.querySelectorAll("span")].find((s) => s.textContent?.trim() === "WATCHLIST");
  const price = [...document.querySelectorAll("span")].find((s) => /^3,7\d\d\.\d\d$/.test(s.textContent ?? ""));
  const logos = [...document.querySelectorAll("aside img")].map((i) => ({ src: i.getAttribute("src"), w: i.naturalWidth, h: i.naturalHeight, loaded: i.complete && i.naturalWidth > 0 }));
  return {
    monoFont: label ? getComputedStyle(label).fontFamily : null,
    monoSize: label ? getComputedStyle(label).fontSize : null,
    priceSize: price ? getComputedStyle(price).fontSize : null,
    logos,
  };
});
console.log(JSON.stringify(out, null, 1));
await page.screenshot({ path: "shots/clear-terminal.png" });
await browser.close();
