import puppeteer from "puppeteer-core";

const base = process.env.AUTH_BASE ?? "http://localhost:3100";
const out = process.env.AUTH_OUT ?? "shots/auth";
const b = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
});

const errors = [];

async function shot(name, path, viewport) {
  const p = await b.newPage();
  p.on("pageerror", (e) => errors.push(`${name}: ${String(e).slice(0, 120)}`));
  p.on("console", (m) => m.type() === "error" && errors.push(`${name} console: ${m.text().slice(0, 120)}`));
  await p.setViewport(viewport);
  await p.goto(`${base}${path}`, { waitUntil: "networkidle2", timeout: 90000 });
  await new Promise((r) => setTimeout(r, 1200));
  await p.screenshot({ path: `${out}-${name}.png` });
  const geo = await p.evaluate(() => {
    const card = document.querySelector("form")?.closest("div");
    const r = card?.getBoundingClientRect();
    const overflow = document.documentElement.scrollWidth > window.innerWidth + 1;
    return { cardW: r ? Math.round(r.width) : null, cardH: r ? Math.round(r.height) : null, overflow, h: window.innerHeight, scrollH: document.documentElement.scrollHeight };
  });
  console.log(name, JSON.stringify(geo));
  await p.close();
}

await shot("login-desk", "/login", { width: 1440, height: 950 });
await shot("login-mobile", "/login", { width: 390, height: 844 });
await shot("register-desk", "/register", { width: 1440, height: 950 });
console.log("errors:", errors.length ? errors.slice(0, 5) : "none");
await b.close();
