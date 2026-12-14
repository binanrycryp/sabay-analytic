import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const m = await page.evaluate(() => {
  const aside = [...document.querySelectorAll("aside")].at(-1);
  const footer = aside?.querySelector("footer p");
  const box = footer?.getBoundingClientRect();
  return {
    text: footer?.innerText,
    lines: box ? Math.round(box.height / parseFloat(getComputedStyle(footer).lineHeight || "12")) : null,
    bottom: box ? Math.round(box.bottom) : null,
    viewport: window.innerHeight,
    overflowX: footer ? footer.scrollWidth > footer.clientWidth + 1 : null,
  };
});
console.log(JSON.stringify(m));
await page.screenshot({ path: "shots/term-final-v8.png", fullPage: false });
await browser.close();
