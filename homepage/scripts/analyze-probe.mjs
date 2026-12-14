import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 900 },
});
const page = await browser.newPage();
const calls = [];
page.on("response", async (res) => {
  const url = res.url();
  if (url.includes("/analysis") || url.includes("/ask") || url.includes("/best")) {
    calls.push({ url: url.split("?")[0], status: res.status() });
  }
});
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4000);
await page.evaluate(() => {
  const b = [...document.querySelectorAll("button")].find((x) => x.textContent?.trim() === "Analyze");
  b?.click();
});
for (let i = 0; i < 30; i += 1) {
  await sleep(1000);
  const hasPlan = await page.evaluate(() =>
    [...document.querySelectorAll("li, span")].some((n) => /^entry$/i.test(n.textContent?.trim() || "")),
  );
  if (hasPlan) break;
}
const info = await page.evaluate(() => ({
  planBar: document.body.innerText.includes("no trade") || [...document.querySelectorAll("li span")].some((s) => s.textContent?.trim() === "entry"),
  bodyHasEntry: document.body.innerText.includes("ENTRY") || document.body.innerText.includes("entry"),
  error: [...document.querySelectorAll("p, span")].map((n) => n.textContent || "").find((t) => /error|refused|failed|limit/i.test(t))?.slice(0, 120) ?? null,
  text: document.body.innerText.slice(0, 200),
}));
console.log(JSON.stringify({ calls, info }, null, 1));
await browser.close();
