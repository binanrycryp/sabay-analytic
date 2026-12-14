import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 8000));
const footer = await page.evaluate(() => {
  const aside = [...document.querySelectorAll("aside")].at(-1);
  return aside ? aside.innerText.split("\n").slice(-3) : "none";
});
const focuses = await page.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => b.innerText.trim() === "Ask AI");
  btn?.click();
  return document.activeElement?.tagName;
});
console.log("footer:", footer, "focus after Ask AI:", focuses);
await browser.close();
