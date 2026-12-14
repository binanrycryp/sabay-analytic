// Expand one headline, press "analyze this headline", and confirm the AI panel
// switches to a single-headline read.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE ?? "http://127.0.0.1:3100";
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 2 });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));

await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await page.evaluate(async (base) => {
  await fetch(`${base}/api/desk/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
  });
}, BASE);

await page.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 3500));

// click the first headline row to expand it
const opened = await page.evaluate(() => {
  const row = document.querySelector("li button[aria-expanded]");
  if (!row) return false;
  row.click();
  return true;
});
await new Promise((r) => setTimeout(r, 400));
const detail = await page.evaluate(() => {
  const text = document.body.innerText;
  return {
    hasAnalyzeOne: /analyze this headline/i.test(text),
    hasTagExplanation: /tagged because this headline contains/i.test(text),
    hasOpenSource: /open source/i.test(text),
  };
});
console.log("expanded:", opened, detail);

const pressedOne = await page.evaluate(() => {
  const button = [...document.querySelectorAll("button")].find((b) => /analyze this headline/i.test(b.innerText));
  if (!button) return false;
  button.click();
  return true;
});
console.log("single press:", pressedOne);

if (pressedOne) {
  await page
    .waitForFunction(() => /headlines read/i.test(document.body.innerText), { timeout: 90_000 })
    .catch(() => {});
  const state = await page.evaluate(() => {
    const text = document.body.innerText;
    const m = text.match(/AI read of these headlines[\s\S]{0,520}/);
    return {
      focusBanner: /ONE HEADLINE ·/i.test(text),
      singleButton: /analyze 1 headline/i.test(text),
      panel: (m ? m[0] : "").slice(0, 420),
    };
  });
  console.log(JSON.stringify(state, null, 2));
}

await page.screenshot({ path: "../shots/ns-one.png", fullPage: false });
console.log("errors:", errors.length ? errors.slice(0, 3) : "none");
await browser.close();
