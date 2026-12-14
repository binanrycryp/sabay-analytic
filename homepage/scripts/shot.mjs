// Screenshot helper. Usage: node scripts/shot.mjs <url> <out> [width] [height] [--full]
import puppeteer from "puppeteer-core";

const args = process.argv.slice(2);
const [url, out, w = "1440", h = "900"] = args;
const full = args.includes("--full");

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: Number(w), height: Number(h), deviceScaleFactor: 2 });
await page.goto(url, { waitUntil: "networkidle0" });
await new Promise((r) => setTimeout(r, 900));
await page.screenshot({ path: out, fullPage: full });
console.log(`wrote ${out}`);
await browser.close();
