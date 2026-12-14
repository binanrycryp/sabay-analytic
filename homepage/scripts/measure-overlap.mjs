import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, args: ["--hide-scrollbars"] });
const p = await b.newPage();
for (const w of [1600, 1280, 1024]) {
  await p.setViewport({ width: w, height: 1000 });
  await p.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await p.evaluate(async (base) => { await fetch(`${base}/api/desk/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, credentials: "include", body: JSON.stringify({ email: "demo@desk.local", password: "demo1234" }) }); }, BASE);
  await p.goto(`${BASE}/news-signals`, { waitUntil: "domcontentloaded" });
  await new Promise(r => setTimeout(r, 4000));
  const res = await p.evaluate(() => {
    const doc = document.documentElement;
    const outside = [];
    for (const el of document.querySelectorAll("main *")) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.right > window.innerWidth + 0.5) outside.push(`${el.tagName} right=${Math.round(r.right)}`);
    }
    // do any two sibling text blocks overlap vertically?
    const overlaps = [];
    for (const li of document.querySelectorAll("li")) {
      const box = li.getBoundingClientRect();
      const inner = [...li.querySelectorAll("*")].filter(e => e.getBoundingClientRect().width > 0);
      for (const el of inner) {
        const r = el.getBoundingClientRect();
        if (r.bottom > box.bottom + 1 || r.right > box.right + 1) overlaps.push(`${li.innerText.split("\n")[0].slice(0,22)} :: ${el.tagName} bottom=${Math.round(r.bottom)} box=${Math.round(box.bottom)}`);
      }
    }
    return { overflowX: doc.scrollWidth - doc.clientWidth, outside: outside.slice(0, 4), overlaps: overlaps.slice(0, 4), rows: document.querySelectorAll("li button[aria-expanded]").length };
  });
  console.log(w, JSON.stringify(res));
}
await b.close();
