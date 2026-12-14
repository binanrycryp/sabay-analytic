import puppeteer from "puppeteer-core";
const BASE = "http://127.0.0.1:3100";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--no-sandbox"],
  defaultViewport: { width: 1440, height: 950 },
});
const page = await browser.newPage();

async function measure(label) {
  return page.evaluate((label) => {
    const out = { label, wordmarks: [], marks: [], overflow: document.documentElement.scrollWidth > window.innerWidth };
    // Wordmark = span holding SABAY + Analytics
    for (const el of document.querySelectorAll("span")) {
      const t = (el.textContent || "").replace(/\s+/g, " ").trim();
      if (t === "SABAY Analytics" || t === "SABAYAnalytics") {
        const r = el.getBoundingClientRect();
        if (r.width === 0) continue;
        const kids = [...el.children].map((c) => {
          const cr = c.getBoundingClientRect();
          const cs = getComputedStyle(c);
          return { text: c.textContent.trim(), w: Math.round(cr.width), h: Math.round(cr.height), fs: cs.fontSize };
        });
        const gap = kids.length > 1 ? Math.round(el.children[1].getBoundingClientRect().left - el.children[0].getBoundingClientRect().right) : null;
        out.wordmarks.push({ w: Math.round(r.width), h: Math.round(r.height), kids, gap });
      }
    }
    for (const svg of document.querySelectorAll('svg[viewBox="0 0 64 64"]')) {
      const r = svg.getBoundingClientRect();
      if (r.width === 0) continue;
      const strokes = [...svg.querySelectorAll("path, circle, rect")].map((n) => ({
        tag: n.tagName,
        stroke: n.getAttribute("stroke"),
        fill: n.getAttribute("fill"),
        sw: n.getAttribute("stroke-width"),
      }));
      out.marks.push({ w: Math.round(r.width), h: Math.round(r.height), parts: strokes.length, strokes });
    }
    return out;
  }, label);
}

const results = [];
for (const route of ["/", "/login", "/pricing", "/about"]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(1600);
  results.push(await measure(route));
}

// signed-in surfaces
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', "sabay@gmail.com", { delay: 3 });
await page.type('input[type="password"]', "Sithy123$$", { delay: 3 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
for (const route of ["/dashboard", "/terminal", "/my-trades", "/settings"]) {
  await page.goto(BASE + route, { waitUntil: "networkidle2" });
  await sleep(2500);
  results.push(await measure(route));
}

console.log(JSON.stringify(results, null, 1));
await browser.close();
