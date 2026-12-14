import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const p = await b.newPage();
await p.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 6000));
const badge = () => p.evaluate(() => {
  const rail = [...document.querySelectorAll("aside")].find((a) => /LLM reasoning/i.test(a.innerText));
  return (rail?.innerText ?? "").split("\n").slice(0, 3).join(" | ");
});
await p.evaluate(() => { [...document.querySelectorAll("button")].filter((el) => el.innerText.trim() === "Analyze").pop()?.click(); });
await new Promise((r) => setTimeout(r, 1000));
const during = await badge();
const symNow = () => p.evaluate(() => document.querySelector("h1")?.innerText ?? "?");
// move to another instrument while the model is still writing
await p.evaluate(() => {
  const w = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("Crypto") && a.innerText.includes("FX"));
  [...(w?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes("BTCUSDT"))?.click();
});
await new Promise((r) => setTimeout(r, 3000));
const afterSwitch = await badge();
const symbolAfter = await symNow();
await new Promise((r) => setTimeout(r, 12000));
const settled = await p.evaluate(() => {
  const rail = [...document.querySelectorAll("aside")].find((a) => /LLM reasoning/i.test(a.innerText));
  const txt = rail?.innerText ?? "";
  return { badge: txt.split("\n").slice(0, 3).join(" | "), saysBtc: txt.includes("BTCUSDT"), hasVerdict: /MODEL SYNTHESIS/i.test(txt) && !/writing the synthesis/i.test(txt) };
});
console.log(JSON.stringify({ during, afterSwitch, symbolAfter, settled }));
await b.close();
