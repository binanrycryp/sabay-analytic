import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
await p.screenshot({ path: "shots/light-idle.png" });
const marks = await p.evaluate(() => {
  const c = document.querySelector('[aria-label="Price chart"]');
  return { chart: c ? Math.round(c.getBoundingClientRect().height) : 0, markerBoxes: /BUY|SELL/.test(document.body.innerText) };
});
await p.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 2200));
await p.screenshot({ path: "shots/light-scan.png" });
const scan = await p.evaluate(() => {
  const a = [...document.querySelectorAll("aside")].find((el) => /LLM reasoning/i.test(el.innerText));
  const t = a?.innerText ?? "";
  return { badge: t.split("\n").slice(0, 2).join(" | "), steps: (t.match(/Read the chart|Analyze the chart|Check the news|Fundamentals|Macro|Decision/g) ?? []).length, showsDesks: /Technical analyst/.test(t) };
});
await new Promise((r) => setTimeout(r, 17000));
await p.screenshot({ path: "shots/light-read.png" });
const done = await p.evaluate(() => {
  const a = [...document.querySelectorAll("aside")].find((el) => /LLM reasoning/i.test(el.innerText));
  const t = a?.innerText ?? "";
  return { badge: t.split("\n").slice(0, 2).join(" | "), showsDesks: /Technical analyst/.test(t), hasSynth: /model synthesis/i.test(t) };
});
console.log(JSON.stringify({ marks, scan, done, errors: errors.slice(0, 2) }));
await b.close();
