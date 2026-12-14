import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 7000));
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.innerText.trim() === "Ask AI")?.click());
await new Promise((r) => setTimeout(r, 600));
console.log("active element:", await page.evaluate(() => document.activeElement?.tagName + " " + (document.activeElement?.getAttribute("placeholder") ?? "")));
await page.keyboard.type("Risk check please");
await page.keyboard.press("Enter");
await new Promise((r) => setTimeout(r, 15000));
console.log("reply:", await page.evaluate(() => {
  const a = [...document.querySelectorAll("aside")].at(-1);
  return a ? a.innerText.replace(/\n+/g, " | ").slice(-420) : "none";
}));
await browser.close();
