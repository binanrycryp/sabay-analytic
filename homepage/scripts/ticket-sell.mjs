import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PLAN = { direction: "BUY", confidence: 72, entry: 3752.5, stop: 3744.1, tp1: 3767.3, tp2: 3781.9, rr: 1.75 };

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 900 },
});
const page = await browser.newPage();
let payload = null;
await page.setRequestInterception(true);
page.on("request", (request) => {
  const url = request.url();
  if (url.includes("/markets/analysis")) {
    (async () => {
      const cookies = await page.cookies();
      const cookie = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
      const res = await fetch(url, { headers: { cookie } });
      const body = await res.json();
      if (body?.data?.decision) body.data.decision = { ...body.data.decision, ...PLAN, score: 0.6, atr: 8 };
      request.respond({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    })().catch(() => request.abort());
    return;
  }
  if (request.method() === "POST" && url.includes("/trades")) {
    payload = JSON.parse(request.postData() || "{}");
    request.respond({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({ ok: true, data: { trade: { id: "trd_t" } } }),
    });
    return;
  }
  request.continue();
});

await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 4 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4000);
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Trade")?.click());
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Analyze")?.click());
for (let i = 0; i < 30; i += 1) {
  await sleep(700);
  const ready = await page.evaluate(() => Boolean(document.querySelector('input[aria-label$="limit price"]')?.value));
  if (ready) break;
}

const setPrice = (v) =>
  page.evaluate((next) => {
    const input = document.querySelector('input[aria-label$="limit price"]');
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, next);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return input.value;
  }, v);

// switch to SELL: the label and the stop-side rule both have to follow
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "SELL")?.click());
await sleep(200);
await setPrice("3740.00");
await sleep(200);
const sell = await page.evaluate(() => {
  const place = [...document.querySelectorAll("button")].find((b) => /^Place /.test(b.textContent || ""));
  return {
    label: place?.textContent?.trim(),
    disabled: place?.disabled,
    priceLabel: document.querySelector('input[aria-label$="price"]')?.getAttribute("aria-label"),
  };
});
await page.evaluate(() => [...document.querySelectorAll("button")].find((b) => /^Place /.test(b.textContent || ""))?.click());
await sleep(600);

// narrow viewport: the row must wrap rather than overflow
await page.setViewport({ width: 900, height: 800 });
await sleep(600);
const narrow = await page.evaluate(() => {
  const input = document.querySelector('input[aria-label$="limit price"]');
  const row = input?.closest("div.border-t") ?? input?.parentElement?.parentElement?.parentElement;
  const r = row?.getBoundingClientRect();
  return {
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    rowWidth: r ? Math.round(r.width) : null,
    rowHeight: r ? Math.round(r.height) : null,
  };
});
await page.screenshot({ path: "shots/order-ticket-narrow.png" });
console.log(JSON.stringify({ sell, payload, narrow }, null, 1));
await browser.close();
