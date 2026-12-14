/**
 * Order-ticket check.
 *
 * Opens the terminal, presses Trade, types a limit price, and intercepts the
 * POST so the payload can be asserted without writing a trade to the desk.
 */
import puppeteer from "puppeteer-core";

const BASE = "http://127.0.0.1:3100";
const EMAIL = "sabay@gmail.com";
const PASSWORD = "Sithy123$$";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 900 },
});
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 160)));
page.on("console", (m) => {
  if (m.type() === "error") errors.push("console: " + m.text().slice(0, 160));
});
let navs = 0;
page.on("framenavigated", (f) => {
  if (f === page.mainFrame()) navs += 1;
});

let payload = null;
const PLAN = {
  direction: "BUY",
  confidence: 72,
  entry: 3752.5,
  stop: 3744.1,
  tp1: 3767.3,
  tp2: 3781.9,
  rr: 1.75,
};

await page.setRequestInterception(true);
page.on("request", (request) => {
  const url = request.url();
  if (url.includes("/markets/analysis")) {
    // Patch the desk's real answer rather than inventing a payload: every other
    // field stays exactly as the API sent it, only the decision becomes
    // tradeable so the ticket has a plan to place against.
    (async () => {
      try {
        const cookies = await page.cookies();
        const cookie = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
        const res = await fetch(url, { headers: { cookie } });
        const body = await res.json();
        if (body?.data?.decision) {
          body.data.decision = { ...body.data.decision, ...PLAN, score: 0.62, atr: 8.4 };
          body.data.available = true;
        }
        request.respond({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
      } catch (error) {
        request.abort();
      }
    })();
    return;
  }
  if (request.method() === "POST" && url.includes("/trades")) {
    payload = JSON.parse(request.postData() || "{}");
    request.respond({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({ ok: true, data: { trade: { id: "trd_test" } } }),
    });
    return;
  }
  request.continue();
});

await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 4 });
await page.type('input[type="password"]', PASSWORD, { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4200);

// open the ticket
const opened = await page.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Trade");
  btn?.click();
  return Boolean(btn);
});
await sleep(600);
const afterOpen = await page.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Trade");
  return {
    pressed: btn?.getAttribute("aria-pressed") ?? null,
    inputs: [...document.querySelectorAll("input")].map((i) => i.getAttribute("aria-label")),
  };
});

// a ticket only places against a real read: run the desk first
const analysed = await page.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Analyze");
  btn?.click();
  return Boolean(btn);
});
let planReady = false;
for (let i = 0; i < 40; i += 1) {
  await sleep(700);
  planReady = await page.evaluate(() => {
    const input = document.querySelector('input[aria-label$="limit price"]');
    return Boolean(input && input.value && input.value !== "");
  });
  if (planReady) break;
}

const state1 = await page.evaluate(() => {
  const price = document.querySelector('input[aria-label$="limit price"], input[aria-label$="market price"]');
  const size = document.querySelector('input[aria-label="Order size"]');
  const place = [...document.querySelectorAll("button")].find((b) => /^Place /.test(b.textContent?.trim() || ""));
  const trade = [...document.querySelectorAll("button")].find((b) => b.textContent?.trim() === "Trade");
  return {
    priceValue: price?.value ?? null,
    sizeValue: size?.value ?? null,
    placeLabel: place?.textContent?.trim() ?? null,
    placeDisabled: place?.disabled ?? null,
    tradePressed: trade?.getAttribute("aria-pressed") ?? null,
  };
});

const setLimit = (value) =>
  page.evaluate((next) => {
    const input = document.querySelector('input[aria-label$="limit price"]');
    if (!input) return null;
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(input, next);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return input.value;
  }, value);

const readState = () =>
  page.evaluate(() => {
    const place = [...document.querySelectorAll("button")].find((b) => /^Place |^No plan/.test(b.textContent?.trim() || ""));
    const warning = [...document.querySelectorAll("span")].find((s) => /wrong side of the stop/.test(s.textContent || ""));
    return { disabled: place?.disabled ?? null, warning: Boolean(warning) };
  });

// a limit under the stop must be refused before any round trip
await setLimit("3740.50");
await sleep(250);
const invalid = await readState();

// a better-but-legal limit: under the read's entry, still above the stop
await setLimit("3750.00");
await sleep(250);
const valid = await readState();
const typed = await page.evaluate(() => document.querySelector('input[aria-label$="limit price"]')?.value ?? null);
const buttonLabel = await page.evaluate(
  () => [...document.querySelectorAll("button")].find((b) => /^Place /.test(b.textContent?.trim() || ""))?.textContent?.trim() ?? null,
);
await page.screenshot({ path: "shots/order-ticket.png" });

const clicked = await page.evaluate(() => {
  const btn = [...document.querySelectorAll("button")].find((b) => /^Place /.test(b.textContent?.trim() || ""));
  if (!btn || btn.disabled) return false;
  btn.click();
  return true;
});
await sleep(900);

const confirmation = await page.evaluate(() => {
  const node = [...document.querySelectorAll("p")].find((p) => /recorded ·/.test(p.textContent || ""));
  const status = [...document.querySelectorAll("span")].find((s) => /recorded /.test(s.textContent || ""));
  return { ticket: node?.textContent?.trim() ?? null, status: status?.textContent?.trim() ?? null };
});
await page.screenshot({ path: "shots/order-ticket-placed.png" });

console.log(
  JSON.stringify(
    { opened, afterOpen, analysed, planReady, state1, invalid, valid, typed, buttonLabel, clicked, payload, confirmation, navs, errors: errors.slice(0, 5) },
    null,
    1,
  ),
);
await browser.close();
