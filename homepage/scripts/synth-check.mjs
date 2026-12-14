import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 9000));
const read = () => page.evaluate(() => {
  const aside = [...document.querySelectorAll("aside")].at(-1);
  const paras = aside ? [...aside.querySelectorAll("p")].map((p) => p.innerText) : [];
  const box = paras.find((t) => t.length > 60 && !t.includes("analysis, not advice"));
  return { text: box ?? "none", count: paras.length };
});
console.log("t0:", JSON.stringify(await read()).slice(0, 300));
await new Promise((r) => setTimeout(r, 4000));
console.log("t+4s:", JSON.stringify(await read()).slice(0, 300));
await browser.close();
