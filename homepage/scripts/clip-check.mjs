import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const out = await page.evaluate(() => {
  const panel = [...document.querySelectorAll("div")].find((d) => d.className.includes("calc(100dvh-196px)"));
  const pb = panel.getBoundingClientRect().bottom;
  const offenders = [];
  panel.querySelectorAll("p,span,div").forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.height > 0 && r.bottom > pb + 1 && r.top < pb + 40) {
      const txt = (el.innerText || "").replace(/\n/g, " ").slice(0, 40);
      if (txt) offenders.push({ txt, over: Math.round(r.bottom - pb) });
    }
  });
  const uniq = [];
  offenders.forEach((o) => { if (!uniq.some((u) => u.txt === o.txt)) uniq.push(o); });
  return { panelBottom: Math.round(pb), offenders: uniq.slice(0, 6) };
});
console.log(JSON.stringify(out, null, 1));
await browser.close();
