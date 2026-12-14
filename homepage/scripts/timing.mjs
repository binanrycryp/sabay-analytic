import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
const rows = [];
const symbols = ["XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "NAS100"];
for (const s of symbols) {
  await p.evaluate((sym) => {
    const w = [...document.querySelectorAll("aside")].find((a) => /Market|WATCHLIST/i.test(a.innerText));
    [...(w?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes(sym))?.click();
  }, s);
  for (const tf of ["1m", "5m", "1h", "4h"]) {
    const t0 = Date.now();
    await p.evaluate((t) => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === t)?.click(); }, tf);
    let bars = null;
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 250));
      bars = await p.evaluate(() => (document.body.innerText.match(/· (\d+) bars/) ?? [])[1] ?? null);
      if (bars && Number(bars) > 50) break;
    }
    rows.push(`${s} ${tf} ${bars ?? "NONE"} ${Date.now() - t0}ms`);
  }
}
console.log(rows.join(" | "));
await b.close();
