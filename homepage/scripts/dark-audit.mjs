import puppeteer from "puppeteer-core";

/**
 * Signs in with the admin account, then walks every desk route and reports:
 *   - light surfaces (anything that is still paper-coloured)
 *   - text that fails 4.5:1 against the surface behind it
 *   - horizontal overflow
 * and saves one screenshot per route.
 */

const BASE = process.env.BASE || "http://127.0.0.1:3100";
const EMAIL = process.env.EMAIL || "sabay@gmail.com";
const PASSWORD = process.env.PASSWORD || "Sithy123$$";

const ROUTES = [
  ["dashboard", "/dashboard"],
  ["terminal", "/terminal"],
  ["chart-analyzer", "/chart-analyzer"],
  ["signals", "/signals"],
  ["news", "/news"],
  ["news-signals", "/news-signals"],
  ["my-trades", "/my-trades"],
  ["backtest", "/backtest"],
  ["alerts", "/alerts"],
  ["settings", "/settings"],
  ["subscription", "/subscription"],
  ["admin", "/admin"],
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 980 },
});

const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));

// sign in through the real form so the cookie is the one a trader gets
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 12 });
await page.type('input[type="password"]', PASSWORD, { delay: 12 });
await Promise.all([
  page.waitForNavigation({ waitUntil: "networkidle2", timeout: 45000 }).catch(() => {}),
  page.click('button[type="submit"]'),
]);
await sleep(1200);
const landed = page.url();
console.log("signed in ->", landed);

const findings = [];

for (const [name, path] of ROUTES) {
  await page.goto(`${BASE}${path}`, { waitUntil: "networkidle2", timeout: 60000 }).catch(() => {});
  await sleep(1600);

  const result = await page.evaluate(() => {
    const parse = (value) => {
      const m = /rgba?\(([^)]+)\)/.exec(value || "");
      if (!m) return null;
      const parts = m[1].split(",").map((n) => parseFloat(n.trim()));
      return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
    };
    const lum = ({ r, g, b }) => {
      const f = (c) => {
        c /= 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
      };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const ratio = (a, b) => {
      const l1 = lum(a);
      const l2 = lum(b);
      return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    };

    const bgOf = (el) => {
      let node = el;
      while (node && node !== document.documentElement) {
        const style = getComputedStyle(node);
        const image = style.backgroundImage;
        // a gradient paints its own surface: use its most opaque stop
        if (image && image.includes("gradient")) {
          const stops = [...image.matchAll(/rgba?\(([^)]+)\)/g)]
            .map((m) => parse(`rgba(${m[1]})`))
            .filter((c) => c && c.a > 0.6)
            .sort((a, b) => b.a - a.a);
          if (stops.length) return { r: stops[0].r, g: stops[0].g, b: stops[0].b, a: 1 };
        }
        const bg = parse(style.backgroundColor);
        if (bg && bg.a > 0.55) return bg;
        node = node.parentElement;
      }
      return parse(getComputedStyle(document.body).backgroundColor) || { r: 8, g: 9, b: 10, a: 1 };
    };

    const light = [];
    for (const el of document.querySelectorAll("main *, aside *, header *, nav *")) {
      const box = el.getBoundingClientRect();
      if (box.width * box.height < 6000) continue;
      const bg = parse(getComputedStyle(el).backgroundColor);
      if (!bg || bg.a < 0.6) continue;
      if (lum(bg) > 0.45) {
        light.push({
          tag: el.tagName.toLowerCase(),
          cls: (el.className || "").toString().slice(0, 90),
          w: Math.round(box.width),
          h: Math.round(box.height),
          bg: `${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)}`,
        });
      }
    }

    const low = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    while (walker.nextNode()) {
      const text = walker.currentNode.textContent.trim();
      if (text.length < 2) continue;
      const el = walker.currentNode.parentElement;
      if (!el || seen.has(el)) continue;
      seen.add(el);
      const style = getComputedStyle(el);
      if (style.visibility === "hidden" || style.display === "none" || parseFloat(style.opacity) < 0.5) continue;
      const box = el.getBoundingClientRect();
      if (box.width < 4 || box.height < 4) continue;
      if (box.top > window.innerHeight) continue;

      const fg = parse(style.color);
      const bg = bgOf(el);
      if (!fg || !bg) continue;
      const size = parseFloat(style.fontSize);
      const bold = parseInt(style.fontWeight, 10) >= 600;
      const large = size >= 24 || (size >= 18.66 && bold);
      const need = large ? 3 : 4.5;
      const got = ratio(fg, bg);
      if (got < need) {
        low.push({
          text: text.slice(0, 32),
          fg: style.color,
          bg: `${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)}`,
          ratio: Math.round(got * 100) / 100,
          size: Math.round(size),
        });
      }
    }

    return {
      light: light.slice(0, 6),
      lightCount: light.length,
      low: low.slice(0, 8),
      lowCount: low.length,
      overflow: document.documentElement.scrollWidth - window.innerWidth,
      title: document.title,
      bodyBg: getComputedStyle(document.body).backgroundColor,
    };
  });

  findings.push({ route: path, ...result });
  await page.screenshot({ path: `shots/dark-${name}.png` });
  console.log(
    `${path.padEnd(16)} light:${String(result.lightCount).padStart(2)}  low:${String(result.lowCount).padStart(2)}  overflow:${result.overflow}`,
  );
}

console.log("\n=== details ===");
for (const f of findings) {
  if (!f.lightCount && !f.lowCount) continue;
  console.log(`\n${f.route}`);
  for (const l of f.light) console.log("  LIGHT", l.bg, l.w + "x" + l.h, l.tag, l.cls);
  for (const l of f.low) console.log("  LOW  ", l.ratio + ":1", l.size + "px", JSON.stringify(l.text), "fg", l.fg, "bg", l.bg);
}
if (errors.length) console.log("\npage errors:", errors.slice(0, 5));

await browser.close();
