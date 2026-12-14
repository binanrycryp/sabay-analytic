// Sign in as the demo (premium) account, open /news-signals, and report what is
// actually on the page: headline rows, symbol tags, and whether the AI read works.
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE ?? "http://127.0.0.1:3100";
const OUT = process.argv[2] ?? "../shots/ns-after.png";

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: true,
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 2 });

const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => {
  if (m.type() === "error") errors.push(`console: ${m.text()}`);
});

// 1. sign in through the real API so the session cookie is first-party
await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
const login = await page.evaluate(
  async (base) => {
    const res = await fetch(`${base}/api/desk/auth/login`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }),
    });
    return { status: res.status, body: await res.text() };
  },
  BASE,
);
console.log("login:", login.status, login.status < 300 ? "ok" : login.body.slice(0, 200));

await page.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 4500));

const report = await page.evaluate(() => {
  const text = document.body.innerText;
  const locked = text.includes("is not in your plan");
  const rows = [...document.querySelectorAll("li")].filter((li) => li.querySelector("a[href^='http']"));
  return {
    locked,
    headlineRows: rows.length,
    firstTitles: rows.slice(0, 3).map((li) => li.innerText.split("\n")[0].slice(0, 80)),
    hasFilterChips: /filter/i.test(text),
    hasAiPanel: /AI read of these headlines/i.test(text),
    hasCalendar: /Release calendar/i.test(text),
    buttons: [...document.querySelectorAll("button")].map((b) => b.innerText.trim()).filter(Boolean).slice(0, 12),
  };
});
console.log(JSON.stringify(report, null, 2));

// 2. press the analyze button and wait for a stance
const pressed = await page.evaluate(() => {
  const button = [...document.querySelectorAll("button")].find((b) => /analyze \d+ headlines/i.test(b.innerText));
  if (!button) return false;
  button.click();
  return true;
});
console.log("analyze pressed:", pressed);
if (pressed) {
  await page.waitForFunction(
    () => /%/.test(document.body.innerText) && /headlines read/.test(document.body.innerText),
    { timeout: 90_000 },
  ).catch(() => {});
  const stance = await page.evaluate(() => {
    const body = document.body.innerText;
    const match = body.match(/AI read of these headlines[\s\S]{0,900}/);
    return match ? match[0].slice(0, 700) : "no panel text";
  });
  console.log("--- stance panel ---\n" + stance);
}

await page.screenshot({ path: OUT, fullPage: true });
console.log(`wrote ${OUT}`);
console.log("page errors:", errors.length ? errors.slice(0, 5) : "none");
await browser.close();
