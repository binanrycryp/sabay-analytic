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
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await page.click('button[type="submit"]');
for (let i = 0; i < 6; i++) {
  await sleep(1000);
  const c = await page.cookies();
  console.log(i, "url:", new URL(page.url()).pathname, "cookies:", c.map(x => x.name + "@" + x.domain + x.path).join(","));
}
await page.goto(`${BASE}/dashboard`, { waitUntil: "networkidle2" });
await sleep(3000);
const c2 = await page.cookies();
console.log("after nav cookies:", c2.map(x => x.name + "@" + x.domain).join(","));
const me = await page.evaluate(async () => (await fetch("/api/desk/me")).status);
console.log("me status in page:", me);
await browser.close();
