import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
console.log(JSON.stringify(await page.evaluate(() => {
  const asides = [...document.querySelectorAll("aside")];
  const watch = asides.find((a) => a.innerText.includes("WATCHLIST"));
  const note = [...(watch?.querySelectorAll("p") ?? [])].find((p) => p.innerText.startsWith("Live feed"));
  const panel = watch?.closest("div.flex.min-h-0");
  return {
    watch: watch ? { h: Math.round(watch.getBoundingClientRect().height), scroll: watch.scrollHeight, overflow: watch.scrollHeight > watch.clientHeight + 2 } : null,
    note: note ? { bottom: Math.round(note.getBoundingClientRect().bottom), lines: Math.round(note.getBoundingClientRect().height / 12), text: note.innerText.slice(0, 40) } : null,
    panelBottom: panel ? Math.round(panel.getBoundingClientRect().bottom) : null,
  };
})));
await browser.close();
