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
for (const [name, route] of [["home", "/"], ["pricing", "/pricing"], ["login", "/login"]]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(1800);
  await page.screenshot({ path: `shots/type-${name}.png` });
}
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
for (const [name, route] of [["dashboard", "/dashboard"], ["terminal", "/terminal"], ["signals", "/signals"], ["my-trades", "/my-trades"], ["settings", "/settings"]]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(3000);
  await page.screenshot({ path: `shots/type-${name}.png` });
}
console.log("ok");
await browser.close();
