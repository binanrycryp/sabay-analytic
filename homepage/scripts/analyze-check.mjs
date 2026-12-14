import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const calls = [];
page.on("response", (r) => { if (r.url().includes("/analysis")) calls.push(`${r.status()} ${r.url().split("?")[1]}`); });
const errors = []; page.on("pageerror", (e) => errors.push(String(e)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 7000));
const state = () => page.evaluate(() => {
  const dock = [...document.querySelectorAll("div")].find((d) => d.className.includes("bottom-[38px]"));
  const t = dock?.innerText.match(/READ [^\n|]+/) ?? dock?.innerText.match(/SCANNING/);
  return t ? t[0] : "no-read-badge";
});
console.log("calls after load:", calls.length, calls);
console.log("badge:", await state());
for (let i = 0; i < 3; i++) {
  const clicked = await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((el) => el.innerText.trim().toLocaleUpperCase().startsWith("ANALYZE")); if (!b) return false; b.click(); return true; });
  await new Promise((r) => setTimeout(r, 4000));
  console.log(`click ${i} (${clicked}) -> calls ${calls.length} badge ${await state()}`);
}
console.log("errors:", errors.slice(0, 3));
await browser.close();
