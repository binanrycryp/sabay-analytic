import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
const nas = await p.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((el) => el.innerText.includes("NAS100"));
  if (!btn) return null;
  const price = [...btn.querySelectorAll("span")].map((s) => s.innerText).filter((t) => /26,|\d{2},\d/.test(t));
  const r = btn.getBoundingClientRect();
  return { text: btn.innerText.replace(/\n/g, " | "), price, w: Math.round(r.width), sw: btn.scrollWidth, cw: btn.clientWidth };
});
await p.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 20000));
const rail = await p.evaluate(() => {
  const a = [...document.querySelectorAll("aside")].find((el) => /LLM reasoning/i.test(el.innerText));
  const footer = [...(a?.querySelectorAll("footer") ?? [])][0];
  const ol = a?.querySelector("ol");
  return {
    rail: a ? { top: Math.round(a.getBoundingClientRect().top), bottom: Math.round(a.getBoundingClientRect().bottom), h: a.clientHeight } : null,
    ol: ol ? { h: ol.clientHeight, sh: ol.scrollHeight, bottom: Math.round(ol.getBoundingClientRect().bottom) } : null,
    footer: footer ? { top: Math.round(footer.getBoundingClientRect().top), bottom: Math.round(footer.getBoundingClientRect().bottom) } : null,
    viewport: window.innerHeight,
  };
});
console.log(JSON.stringify({ nas, rail }));
await b.close();
