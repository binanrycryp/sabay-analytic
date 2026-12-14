import puppeteer from "puppeteer-core";
const base = process.env.AUTH_BASE ?? "http://localhost:3103";
const b = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"] });
const p = await b.newPage();
await p.setViewport({ width: 1440, height: 950 });
await p.setRequestInterception(true);
p.on("request", (r) => {
  if (r.url().includes("/auth/google/status")) {
    return r.respond({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, data: { configured: true, redirect_uri: "http://localhost:3100/api/desk/auth/google/callback" } }) });
  }
  r.continue();
});
await p.goto(`${base}/login`, { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 1000));
const g = await p.evaluate(() => { const btn = [...document.querySelectorAll("button")].find((e) => /Google/i.test(e.innerText)); return { label: btn?.innerText, disabled: btn?.disabled }; });
await p.screenshot({ path: "shots/auth-google-ready.png" });

await p.click('[role="tab"]:nth-of-type(2)');
await p.type("input[autocomplete=name]", "Dara Sok");
await p.type("input[autocomplete=email]", "dara.sok@example.com");
await p.type("input[autocomplete=new-password]", "SabayDesk2026!");
await new Promise((r) => setTimeout(r, 400));
await p.screenshot({ path: "shots/auth-signup-filled.png" });

// error state: bad email
await p.evaluate(() => { const i = document.querySelector("input[autocomplete=email]"); i.value = ""; });
await p.type("input[autocomplete=email]", "not-an-email");
await p.click('button[type="submit"]');
await new Promise((r) => setTimeout(r, 400));
const alert = await p.evaluate(() => document.querySelector('[role="alert"]')?.textContent?.trim() ?? null);
await p.screenshot({ path: "shots/auth-signup-error.png" });
console.log(JSON.stringify({ google: g, alert }));
await b.close();
