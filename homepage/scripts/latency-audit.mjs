import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const net = [];
page.on("requestfinished", (r) => { const u = r.url(); if (u.includes("/api/desk/markets/")) net.push({ t: Date.now(), url: u.replace(/^.*\/markets\//, "") }); });
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 60000 });
await new Promise((r) => setTimeout(r, 4000));

// watch the big header price for 40s
const samples = await page.evaluate(async () => {
  const out = [];
  const el = [...document.querySelectorAll("span")].find((s) => /^[\d,]+\.\d\d$/.test(s.textContent ?? "") && s.className.includes("text-[22px]"));
  const read = () => el?.textContent ?? "none";
  const start = performance.now();
  let last = read();
  out.push({ ms: 0, price: last });
  while (performance.now() - start < 40000) {
    await new Promise((r) => setTimeout(r, 200));
    const now = read();
    if (now !== last) { out.push({ ms: Math.round(performance.now() - start), price: now }); last = now; }
  }
  return out;
});
console.log("header price changes over 40s:", JSON.stringify(samples));

const byUrl = {};
for (const n of net) { const k = n.url.split("&count")[0].split("?")[0]; byUrl[k] = (byUrl[k] ?? 0) + 1; }
console.log("requests in ~46s:", JSON.stringify(byUrl));
const chartCalls = net.filter((n) => n.url.includes("candles"));
console.log("candle poll gaps (s):", chartCalls.slice(1).map((n, i) => ((n.t - chartCalls[i].t) / 1000).toFixed(1)).join(", "));
await browser.close();
