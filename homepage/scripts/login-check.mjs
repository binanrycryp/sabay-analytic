import puppeteer from "puppeteer-core";

const browser = await puppeteer.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: "new", args: ["--no-sandbox"], defaultViewport: { width: 1440, height: 950 } });
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 100)));
await page.goto("http://127.0.0.1:3100/login", { waitUntil: "networkidle2", timeout: 90000 });
await new Promise((r) => setTimeout(r, 3000));
await page.screenshot({ path: "shots/login-light.png" });

const report = await page.evaluate(() => {
  const rgb = (c) => (c.match(/\d+/g) || []).map(Number).slice(0, 3);
  const lum = ([r, g, b]) => {
    const f = (v) => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const ratio = (a, b) => {
    const l1 = lum(rgb(a));
    const l2 = lum(rgb(b));
    return Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 10) / 10;
  };
  const bgOf = (el) => {
    let n = el;
    while (n) {
      const c = getComputedStyle(n).backgroundColor;
      if (c && c !== "rgba(0, 0, 0, 0)" && c !== "transparent") return c;
      n = n.parentElement;
    }
    return "rgb(255,255,255)";
  };
  const sample = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const cs = getComputedStyle(el);
    return { text: el.innerText?.slice(0, 40), color: cs.color, bg: bgOf(el), contrast: ratio(cs.color, bgOf(el)), size: cs.fontSize };
  };
  const h2 = document.querySelector("h2");
  const cta = [...document.querySelectorAll("button")].find((b) => /Sign in to the desk|Create my account/i.test(b.innerText));
  const google = [...document.querySelectorAll("button")].find((b) => /Google/i.test(b.innerText));
  const inputs = [...document.querySelectorAll("input")].filter((i) => i.type !== "checkbox");
  return {
    h2: sample("h2"),
    page: getComputedStyle(document.body).backgroundColor,
    cta: cta ? { label: cta.innerText.trim(), bg: getComputedStyle(cta).backgroundColor, color: getComputedStyle(cta).color, contrast: ratio(getComputedStyle(cta).color, getComputedStyle(cta).backgroundColor), h: Math.round(cta.getBoundingClientRect().height) } : null,
    google: google ? { label: google.innerText.trim(), disabled: google.disabled, bg: getComputedStyle(google).backgroundColor, color: getComputedStyle(google).color } : null,
    inputs: inputs.map((i) => ({ placeholder: i.placeholder, bg: getComputedStyle(i.parentElement).backgroundColor, border: getComputedStyle(i.parentElement).borderColor })),
    tab: sample('[role="tab"][aria-selected="true"]'),
    visual: Boolean(document.querySelector("aside")),
    horizontalOverflow: document.documentElement.scrollWidth - window.innerWidth,
    iframe: document.querySelectorAll("iframe").length,
    h2Size: h2 ? getComputedStyle(h2).fontSize : null,
  };
});

// mobile pass
await page.setViewport({ width: 390, height: 844, isMobile: true, deviceScaleFactor: 2 });
await new Promise((r) => setTimeout(r, 800));
const mobile = await page.evaluate(() => ({
  docW: document.documentElement.scrollWidth,
  winW: window.innerWidth,
  asideVisible: Boolean(document.querySelector("aside") && getComputedStyle(document.querySelector("aside")).display !== "none"),
}));
await page.screenshot({ path: "shots/login-light-mobile.png" });

console.log(JSON.stringify({ ...report, mobile, errors }, null, 1));
await browser.close();
