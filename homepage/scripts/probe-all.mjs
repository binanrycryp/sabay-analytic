import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
const bad = [];
p.on("requestfailed", (r) => bad.push(`${r.url().split("?")[0].split("/api/v1")[1]} ${r.failure()?.errorText}`));
p.on("response", (r) => { if (r.url().includes("/api/v1") && r.status() >= 400) bad.push(`${r.url().split("?")[0].split("/api/v1")[1]} ${r.status()}`); });
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
const symbols = ["XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO"];
const tfs = ["1m", "5m", "15m", "30m", "1h", "4h", "1d"];
const out = [];
for (const s of symbols) {
  await p.evaluate((sym) => {
    const w = [...document.querySelectorAll("aside")].find((a) => /Market|WATCHLIST/i.test(a.innerText));
    [...(w?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes(sym))?.click();
  }, s);
  await new Promise((r) => setTimeout(r, 2500));
  for (const tf of tfs) {
    await p.evaluate((t) => { [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === t)?.click(); }, tf);
    await new Promise((r) => setTimeout(r, 2200));
    const state = await p.evaluate(() => {
      const txt = document.body.innerText;
      const err = /loading live bars|no provider data|feed offline|unavailable/i.test(txt);
      const bars = (txt.match(/· (\d+) bars/) ?? [])[1] ?? null;
      return { bars, err };
    });
    out.push(`${s} ${tf} bars=${state.bars}`);
  }
}
console.log(JSON.stringify({ bad: [...new Set(bad)].slice(0, 12), rows: out }, null, 0));
await b.close();
