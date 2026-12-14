import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 7000));

const readDock = () => page.evaluate(() => {
  const dock = [...document.querySelectorAll("div")].find((d) => d.className.includes("bottom-[38px]"));
  return dock ? dock.innerText.replace(/\n+/g, " | ").slice(0, 240) : "no dock";
});

const clickText = (text) => page.evaluate((t) => {
  const b = [...document.querySelectorAll("button")].find((el) => el.textContent?.trim() === t);
  if (!b) return false;
  b.click(); return true;
}, text);

console.log("BEFORE:", await readDock());
console.log("click Analyze:", await clickText("Analyze"));
await new Promise((r) => setTimeout(r, 2500));
console.log("MID:", await readDock());
await new Promise((r) => setTimeout(r, 6000));
console.log("AFTER:", await readDock());

// switch to Analysis tab and read it
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Analysis")?.click());
await new Promise((r) => setTimeout(r, 800));
const analysis = await page.evaluate(() => {
  const dock = [...document.querySelectorAll("div")].find((d) => d.className.includes("bottom-[38px]"));
  return dock ? dock.innerText.replace(/\n+/g, " | ").slice(0, 420) : "no dock";
});
console.log("ANALYSIS TAB:", analysis);

// best setup
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Scan")?.click());
await new Promise((r) => setTimeout(r, 300));
const tfBefore = await page.evaluate(() => document.body.innerText.match(/XAUUSD · (\w+)/)?.[1]);
console.log("click Best setup:", await clickText("Best setup"));
await new Promise((r) => setTimeout(r, 9000));
const tfAfter = await page.evaluate(() => document.body.innerText.match(/XAUUSD · (\w+)/)?.[1]);
console.log("timeframe before/after:", tfBefore, tfAfter);
console.log("errors:", errors.slice(0, 3));
await browser.close();
