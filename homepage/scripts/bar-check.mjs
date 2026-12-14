import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));
await page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((el) => el.innerText.trim().toUpperCase().startsWith("ANALYZE")); b?.click(); });
const samples = [];
for (let i = 0; i < 6; i++) {
  await new Promise((r) => setTimeout(r, 900));
  samples.push(await page.evaluate(() => {
    const aside = [...document.querySelectorAll("aside")].at(-1);
    const track = [...aside.querySelectorAll("div")].find((d) => d.className.includes("h-[4px]"));
    const fill = track?.firstElementChild;
    return { w: fill ? Math.round(fill.getBoundingClientRect().width) : null, badge: [...aside.querySelectorAll("span")].find((s) => s.textContent?.startsWith("scanning") || s.textContent === "ready")?.textContent };
  }));
}
console.log(JSON.stringify(samples));
await browser.close();
