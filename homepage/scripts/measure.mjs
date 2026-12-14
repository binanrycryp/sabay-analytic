import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
const info = await p.evaluate(() => {
  const w = [...document.querySelectorAll("aside")].find((a) => /Market|WATCHLIST/i.test(a.innerText));
  const rows = [...(w?.querySelectorAll("button") ?? [])].map((el) => {
    const r = el.getBoundingClientRect();
    return { text: el.innerText.replace(/\n/g, " ").slice(0, 60), w: Math.round(r.width), sw: el.scrollWidth };
  });
  const rail = [...document.querySelectorAll("aside")].find((a) => /LLM reasoning/i.test(a.innerText));
  return { rows, railH: rail?.clientHeight, railScroll: rail?.scrollHeight, railOverflow: rail ? getComputedStyle(rail).overflow : null };
});
console.log(JSON.stringify(info, null, 1));
await b.close();
