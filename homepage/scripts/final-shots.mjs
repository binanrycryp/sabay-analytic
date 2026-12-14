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
await sleep(4000);
const cookies = (await page.cookies()).map((c) => c.name);
for (const [name, route] of [["dashboard", "/dashboard"], ["terminal", "/terminal"], ["signals", "/signals"], ["my-trades", "/my-trades"], ["news", "/news"], ["settings", "/settings"], ["subscription", "/subscription"]]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(3500);
  const banner = await page.evaluate(() => document.body.innerText.includes("Sign in to load this page"));
  await page.screenshot({ path: `shots/final-${name}.png`, fullPage: false });
  console.log(name, "signinBanner:", banner);
}
console.log("cookies:", cookies);
await browser.close();
