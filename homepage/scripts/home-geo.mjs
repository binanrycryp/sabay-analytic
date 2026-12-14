import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1440, height: 1000 } });
const p = await b.newPage();
const errors = []; p.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));
await p.goto("http://127.0.0.1:3106/", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 3500));
const geo = await p.evaluate(() => {
  const overflow = [...document.querySelectorAll("section *")].filter((el) => el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflow === "visible").length;
  const clipped = [...document.querySelectorAll("section *")].filter((el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && (r.right > window.innerWidth + 2 || r.left < -2);
  }).length;
  const ids = [...document.querySelectorAll("section[id]")].map((s) => s.id);
  const pricing = document.querySelector("#pricing");
  return {
    ids,
    pageHeight: document.body.scrollHeight,
    horizontalOverflowEls: overflow,
    offscreenEls: clipped,
    sections: [...document.querySelectorAll("section[id]")].map((s) => ({ id: s.id, h: Math.round(s.getBoundingClientRect().height) })),
    hasIframe: Boolean(document.querySelector("iframe")),
    pricingTableText: pricing?.innerText.split("\n").slice(-4).join(" | "),
  };
});
await p.screenshot({ path: "shots/home-full.png", fullPage: true });
console.log(JSON.stringify({ ...geo, errors: errors.slice(0, 2) }));
await b.close();
