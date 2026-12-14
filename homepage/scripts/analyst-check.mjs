import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 140)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 8000));
const click = () => page.evaluate(() => { const b = [...document.querySelectorAll("button")].find((el) => el.innerText.trim().toUpperCase().startsWith("ANALYZE")); b?.click(); });
await click();
const timeline = [];
for (let i = 0; i < 8; i++) {
  await new Promise((r) => setTimeout(r, 800));
  timeline.push(await page.evaluate(() => {
    const aside = [...document.querySelectorAll("aside")].at(-1);
    const heads = [...aside.querySelectorAll("h3")].map((h) => h.textContent.trim());
    const badge = [...aside.querySelectorAll("span")].find((s) => /^scanning|^ready/.test(s.textContent ?? ""))?.textContent;
    return `${badge} :: ${heads.join(" > ")}`;
  }));
}
console.log(timeline.join("\n"));
console.log("markers-on-chart:", await page.evaluate(() => document.querySelectorAll("canvas").length));
await page.screenshot({ path: "shots/analyst-desks.png" });
console.log("errors:", errors.slice(0, 3));
await browser.close();
