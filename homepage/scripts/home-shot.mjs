import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1440, height: 1000 } });
const p = await b.newPage();
const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await p.goto("http://127.0.0.1:3106/", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 4000));
await p.screenshot({ path: "shots/home-top.png" });
const anchors = await p.evaluate(() => ({
  hasVideo: Boolean(document.querySelector("iframe")),
  sections: [...document.querySelectorAll("section[id]")].map((s) => s.id),
  plans: [...document.querySelectorAll("h3")].map((h) => h.innerText).filter((t) => /^(Free|Plus|Pro|Premium)$/.test(t)),
  prices: [...document.querySelectorAll("section#pricing span")].map((s) => s.textContent?.trim()).filter((t) => /^\$\d+$/.test(t ?? "")),
}));
// capture the three rebuilt sections individually
for (const [id, file] of [["features","home-features.png"],["markets","home-markets.png"],["cta","home-cta.png"],["pricing","home-pricing.png"]]) {
  const el = await p.$(`#${id}`);
  if (el) await el.screenshot({ path: `shots/${file}` });
}
console.log(JSON.stringify({ ...anchors, errors: errors.slice(0, 2) }));
await b.close();
