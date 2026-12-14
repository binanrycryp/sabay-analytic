import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 1000 },
});
const page = await browser.newPage();
page.on("response", async (r) => {
  if (r.url().includes("auth/login")) console.log("login resp", r.status(), JSON.stringify(r.headers()["set-cookie"] ?? null).slice(0, 100));
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.waitForSelector('input[type="email"]');
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 5 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 5 });
await sleep(300);
await page.click('button[type="submit"]');
await sleep(3500);
console.log("url", new URL(page.url()).pathname);
console.log("cookies", (await page.cookies()).map(c => c.name + "@" + c.domain + c.path));
await browser.close();
