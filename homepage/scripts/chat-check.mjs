import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 6000));
const before = await page.$$eval("aside", (els) => els.map((e) => e.innerText.length));
// click the "Analyze this chart" suggestion in the AI console
const clicked = await page.evaluate(() => {
  const buttons = [...document.querySelectorAll("button")];
  const target = buttons.find((b) => b.textContent?.trim() === "Analyze this chart");
  if (target) { target.click(); return true; }
  return false;
});
await new Promise((r) => setTimeout(r, 18000));
const transcript = await page.evaluate(() => {
  const asides = [...document.querySelectorAll("aside")];
  const chat = asides[asides.length - 1];
  return chat ? chat.innerText.slice(0, 700) : "no aside";
});
console.log(JSON.stringify({ clicked, errors: errors.slice(0, 5), transcript }, null, 1));
await browser.close();
