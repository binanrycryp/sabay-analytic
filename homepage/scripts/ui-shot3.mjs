import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 100)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 5000));
await page.evaluate(() => {
  const w = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("Market"));
  [...(w?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes("BTCUSDT"))?.click();
});
await new Promise((r) => setTimeout(r, 3500));
await page.evaluate(() => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === "5m")?.click(); });
await new Promise((r) => setTimeout(r, 4000));
await page.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 20000));
await page.screenshot({ path: "shots/ui-v4.png" });
const info = await page.evaluate(() => ({
  dock: (document.querySelector("section")?.innerText ?? "").split("\n").slice(0, 3).join(" | "),
  panel: [...document.querySelectorAll("h2,h3")].map((h) => h.innerText).filter(Boolean).slice(-6),
  status: [...document.querySelectorAll("div")].map((d) => d.innerText).find((t) => t?.startsWith("BIQUOTE"))?.split("\n")[0]?.slice(0, 90) ?? null,
}));
console.log(JSON.stringify({ ...info, errors: errors.slice(0, 2) }));
await browser.close();
