import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
await p.screenshot({ path: "shots/ui-v5-idle.png" });
const before = await p.evaluate(() => document.body.innerText.includes("no read yet") || document.body.innerText.includes("NO READ YET"));
await p.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 18000));
await p.screenshot({ path: "shots/ui-v5-read.png" });
const info = await p.evaluate(() => ({
  dock: (document.querySelector("section")?.innerText ?? "").split("\n").slice(0, 3).join(" | "),
  chartH: Math.round(document.querySelector('[aria-label="Price chart"]')?.getBoundingClientRect().height ?? 0),
  headerButtons: [...document.querySelectorAll("header button")].map((el) => el.innerText.trim()).filter(Boolean),
}));
console.log(JSON.stringify({ idleNoRead: before, ...info, errors: errors.slice(0, 2) }));
await b.close();
