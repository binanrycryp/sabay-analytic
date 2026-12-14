// Does the terminal fire an analysis on its own, without a click?
import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000 });
const calls = [];
p.on("request", (r) => {
  const u = r.url();
  if (/markets\/(analysis|analyze|best-setup|panel)|agents\/analyze/.test(u)) calls.push(`${r.method()} ${u.replace(BASE, "")}`);
});
await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
await p.evaluate(async (base) => { await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) }); }, BASE);
await p.goto(`${BASE}/terminal`, { waitUntil: "domcontentloaded" });
await new Promise((r) => setTimeout(r, 20000));
console.log("analysis calls without a click:", calls.length ? calls : "none");
const txt = await p.evaluate(() => document.body.innerText.slice(0, 400));
console.log("visible:", JSON.stringify(txt.slice(0, 220)));
await b.close();
