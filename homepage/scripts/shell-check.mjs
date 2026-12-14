import puppeteer from "puppeteer-core";
const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1600, height: 1000 } });
const page = await browser.newPage();
const grab = async (path, file) => {
  await page.goto(`http://127.0.0.1:3106${path}`, { waitUntil: "networkidle2", timeout: 90000 });
  await new Promise((r) => setTimeout(r, 8000));
  const nav = await page.evaluate(() => {
    const aside = document.querySelector("aside");
    return aside ? aside.innerText.replace(/\n+/g, "|").slice(0, 260) : "no aside";
  });
  await page.screenshot({ path: file });
  return nav;
};
console.log("DASHBOARD NAV:", await grab("/dashboard", "shots/shell-dashboard.png"));
console.log("TERMINAL NAV :", await grab("/terminal", "shots/shell-terminal.png"));
await browser.close();
