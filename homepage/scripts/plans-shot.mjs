import puppeteer from "puppeteer-core";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1500, height: 1000 } });
const page = await b.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(String(e).slice(0, 90)));

async function login(email, password) {
  await page.goto("http://127.0.0.1:3106/login", { waitUntil: "networkidle2", timeout: 90000 });
  await new Promise((r) => setTimeout(r, 2500));
  await page.evaluate((e, p) => {
    const inputs = [...document.querySelectorAll("input")];
    const setValue = (el, value) => {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
      setter.call(el, value);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    };
    setValue(inputs.find((i) => i.type === "email"), e);
    setValue(inputs.find((i) => i.type === "password"), p);
  }, email, password);
  await new Promise((r) => setTimeout(r, 300));
  await page.evaluate(() => [...document.querySelectorAll("button")].find((el) => /Sign in to the desk/i.test(el.innerText))?.click());
  await new Promise((r) => setTimeout(r, 5000));
}

await login("sabay@gmail.com", "Sithy123$$");
const adminNav = await page.evaluate(() => /Admin console/i.test(document.body.innerText));
await page.goto("http://127.0.0.1:3106/subscription", { waitUntil: "networkidle2" });
await new Promise((r) => setTimeout(r, 3500));
await page.screenshot({ path: "shots/plans.png", fullPage: true });
const prices = await page.evaluate(() => [...document.querySelectorAll("button")].map((el) => el.innerText).filter((t) => /\$\d+/.test(t)).map((t) => t.replace(/\n/g, " ").slice(0, 60)).slice(0, 4));
await page.goto("http://127.0.0.1:3106/admin", { waitUntil: "networkidle2" });
await new Promise((r) => setTimeout(r, 4000));
await page.screenshot({ path: "shots/admin.png", fullPage: true });
const adminRows = await page.evaluate(() => document.querySelectorAll("tbody tr").length);

await page.evaluate(async () => { await fetch("/api/desk/auth/logout", { method: "POST" }).catch(() => {}); });
console.log(JSON.stringify({ adminNav, prices, adminRows, errors: errors.slice(0, 2) }));
await b.close();
