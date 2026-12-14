import puppeteer from "puppeteer-core";

const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1440, height: 950 } });
const page = await b.newPage();
const errs = [];
page.on("pageerror", (e) => errs.push(String(e).slice(0, 90)));

const report = {};

for (const [name, url] of [["login", "/login"], ["register", "/register"], ["home", "/"]]) {
  await page.goto(`http://127.0.0.1:3100${url}`, { waitUntil: "networkidle2", timeout: 90000 });
  await new Promise((r) => setTimeout(r, 2200));
  report[name] = await page.evaluate(() => {
    const muted = [...document.querySelectorAll("p,span,dt,label")].filter((el) => {
      const c = getComputedStyle(el).color;
      return /rgb\(111, 114, 100\)|rgb\(138, 141, 128\)/.test(c);
    }).length;
    return {
      overflow: document.documentElement.scrollWidth - window.innerWidth,
      iframe: document.querySelectorAll("iframe").length,
      mutedNodes: muted,
      sections: [...document.querySelectorAll("section[id]")].map((s) => s.id),
      heading: document.querySelector("h1,h2")?.innerText.slice(0, 60) ?? null,
    };
  });
  await page.screenshot({ path: `shots/final-${name}.png`, fullPage: name === "home" });
}

// mobile pass on the two auth screens
await page.setViewport({ width: 390, height: 844, isMobile: true });
for (const url of ["/login", "/register"]) {
  await page.goto(`http://127.0.0.1:3100${url}`, { waitUntil: "networkidle2" });
  await new Promise((r) => setTimeout(r, 1200));
  report[`mobile${url}`] = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    ctaVisible: Boolean([...document.querySelectorAll("button")].find((x) => /Sign in to the desk|Create my account/.test(x.innerText))),
  }));
}
await page.screenshot({ path: "shots/final-login-mobile.png" });

console.log(JSON.stringify({ ...report, errs }, null, 1));
await b.close();
