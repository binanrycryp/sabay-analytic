import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 8000));
const out = await page.evaluate(() => {
  const panel = [...document.querySelectorAll("div")].find((d) => d.className.includes("flex-1 min-h-0"));
  const pb = panel ? Math.round(panel.getBoundingClientRect().bottom) : null;
  const footer = document.querySelector("footer");
  const offenders = [];
  if (panel) panel.querySelectorAll("p,span,div").forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.height > 0 && r.bottom > (pb ?? 0) + 1 && el.innerText.trim()) offenders.push(el.innerText.slice(0, 30));
  });
  return { panelBottom: pb, footerTop: footer ? Math.round(footer.getBoundingClientRect().top) : null, docScroll: document.body.scrollHeight > window.innerHeight + 4, offenders: offenders.slice(0, 3) };
});
console.log(JSON.stringify(out));
await page.screenshot({ path: "shots/shell-terminal-final.png" });
await browser.close();
