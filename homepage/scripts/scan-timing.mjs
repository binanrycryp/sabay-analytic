import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const click = () => page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((el) => el.innerText.trim().toUpperCase().startsWith("ANALYZE")); if (b) { b.click(); return true; } return false; });
console.log("click:", await click());
const log = await page.evaluate(async () => {
  const panel = [...document.querySelectorAll("aside")].at(-1);
  const marks = [];
  const t0 = performance.now();
  let last = "";
  for (let i = 0; i < 110; i++) {
    const state = [...panel.querySelectorAll("div")].map((d) => d.innerText.split("\n")[0]).join("|");
    const running = [...panel.querySelectorAll("span")].filter((s) => /running…|waiting for model…/.test(s.textContent ?? "")).map((s) => s.textContent.trim());
    const done = [...panel.querySelectorAll("span")].filter((s) => s.textContent?.trim() === "ok").length;
    const key = `${done}|${running.join(",")}`;
    if (key !== last) {
      marks.push({ ms: Math.round(performance.now() - t0), done, running: running.join(",") });
      last = key;
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  return marks;
});
console.log(JSON.stringify(log.slice(0, 20), null, 1));
await browser.close();
