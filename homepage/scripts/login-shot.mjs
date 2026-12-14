import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1440, height: 950 } });
const p = await b.newPage();
const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await p.goto("http://127.0.0.1:3106/login", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 3500));
await p.screenshot({ path: "shots/login.png" });
const state = await p.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((el) => /Google/i.test(el.innerText));
  return { label: btn?.innerText.trim(), disabled: btn?.disabled, note: document.querySelector("#google-state")?.textContent?.trim() };
});
await p.evaluate(() => { [...document.querySelectorAll("button")].find((el) => /Google/i.test(el.innerText))?.click(); });
await new Promise((r) => setTimeout(r, 1200));
const after = await p.evaluate(() => document.querySelector('[role="alert"]')?.textContent?.trim() ?? null);
console.log(JSON.stringify({ state, after, errors: errors.slice(0, 2) }));
await b.close();
