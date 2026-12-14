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
const log = [];
page.on("response", async (res) => {
  const u = res.url();
  if (u.includes("/api/")) {
    let body = "";
    try { body = (await res.text()).slice(0, 160); } catch {}
    log.push({ status: res.status(), url: u.replace(BASE, ""), body });
  }
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await page.click('button[type="submit"]');
await sleep(4000);
const after = await page.evaluate(() => ({
  url: location.pathname,
  err: [...document.querySelectorAll('p')].map(e=>e.textContent.trim()).filter(Boolean).slice(0,5),
}));
console.log(JSON.stringify({ log, after, cookies: (await page.cookies()).map(c=>c.name) }, null, 1));
await browser.close();
