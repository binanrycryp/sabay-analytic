import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
console.log(JSON.stringify(await page.evaluate(() => {
  const root = getComputedStyle(document.documentElement);
  const watch = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST"));
  const row = watch?.querySelector("button span span");
  const label = watch ? [...watch.querySelectorAll("span")].find((s) => s.textContent?.trim().toUpperCase() === "WATCHLIST") : null;
  return {
    varMono: root.getPropertyValue("--font-mono").trim().slice(0, 60),
    varSans: root.getPropertyValue("--font-sans").trim().slice(0, 60),
    fontLoaded: document.fonts.check('12px "JetBrains Mono"'),
    labelFont: label ? getComputedStyle(label).fontFamily.slice(0, 60) : null,
    labelSize: label ? getComputedStyle(label).fontSize : null,
    rowFont: row ? getComputedStyle(row).fontFamily.slice(0, 60) : null,
    rowSize: row ? getComputedStyle(row).fontSize : null,
  };
}), null, 1));
await browser.close();
