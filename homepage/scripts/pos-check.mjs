import puppeteer from "puppeteer-core";

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1600, height: 1000 },
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 140)));
await page.goto("http://127.0.0.1:3106/terminal", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 7000));

// crypto reads are usually directional, so the LONG/SHORT marker is visible
await page.evaluate(() => {
  const watch = [...document.querySelectorAll("aside")].find((a) => a.innerText.includes("WATCHLIST"));
  const button = [...(watch?.querySelectorAll("button") ?? [])].find((el) => el.innerText.includes("ETHUSDT"));
  button?.click();
});
await new Promise((r) => setTimeout(r, 5000));
await page.evaluate(() => { const tf = [...document.querySelectorAll("button")].find((el) => el.innerText.trim() === "5m"); tf?.click(); });
await new Promise((r) => setTimeout(r, 7000));

const info = await page.evaluate(() => {
  const aside = [...document.querySelectorAll("aside")].at(-1);
  const lines = aside
    ? aside.innerText.split("\n").filter((line) => /LONG|SHORT|NO TRADE|Signal|confidence|Technical|Fundamentals|Sentiment|News/.test(line)).slice(0, 10)
    : [];
  const chip = [...document.querySelectorAll("span")].find((s) => /^(▲|▼)\s*(LONG|SHORT)/.test(s.textContent ?? ""));
  return { desk: lines, positionChip: chip?.textContent ?? null };
});
console.log(JSON.stringify(info, null, 1));
await page.screenshot({ path: "shots/position-labels.png" });
console.log("errors:", errors.slice(0, 2));
await browser.close();
