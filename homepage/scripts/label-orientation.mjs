/**
 * Orientation check: every BUY tail must leave the plate's TOP border and point
 * up at the bar; every SELL tail must leave the BOTTOM border and point down.
 * Reads the composited chart canvas, so it measures what is actually painted.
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
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 4 });
await page.type('input[type="password"]', PASSWORD, { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(4200);

const tf = process.argv[2];
if (tf) {
  await page.evaluate((want) => {
    const btn = [...document.querySelectorAll("button")].find((b) => (b.textContent || "").trim().toLowerCase() === want);
    btn?.click();
  }, tf.toLowerCase());
  await sleep(3600);
}

const result = await page.evaluate(() => {
  const holder = document.querySelector("[aria-label='Price chart']");
  const layers = [...holder.querySelectorAll("canvas")];
  const base = layers[0];
  const copy = document.createElement("canvas");
  copy.width = base.width;
  copy.height = base.height;
  const ctx = copy.getContext("2d");
  for (const layer of layers) ctx.drawImage(layer, 0, 0);
  const { data, width, height } = ctx.getImageData(0, 0, copy.width, copy.height);

  const at = (x, y) => {
    const i = (y * width + x) * 4;
    return { r: data[i], g: data[i + 1], b: data[i + 2], a: data[i + 3] };
  };
  const near = (p, r, g, b, tol = 8) =>
    p.a > 200 && Math.abs(p.r - r) <= tol && Math.abs(p.g - g) <= tol && Math.abs(p.b - b) <= tol;
  const isBuy = (p) => near(p, 38, 162, 105);
  const isSell = (p) => near(p, 204, 47, 58);

  const mask = new Uint8Array(width * height);
  for (let y = 0; y < height; y += 1)
    for (let x = 0; x < width; x += 1) {
      const p = at(x, y);
      mask[y * width + x] = isBuy(p) ? 1 : isSell(p) ? 2 : 0;
    }

  const seen = new Uint8Array(width * height);
  const out = [];
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const idx = y * width + x;
      if (!mask[idx] || seen[idx]) continue;
      const side = mask[idx] === 1 ? "BUY" : "SELL";
      const stack = [[x, y]];
      seen[idx] = 1;
      let minX = x;
      let maxX = x;
      let minY = y;
      let maxY = y;
      while (stack.length) {
        const [cx, cy] = stack.pop();
        if (cx < minX) minX = cx;
        if (cx > maxX) maxX = cx;
        if (cy < minY) minY = cy;
        if (cy > maxY) maxY = cy;
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const nx = cx + dx;
          const ny = cy + dy;
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
          const ni = ny * width + nx;
          if (seen[ni] || mask[ni] !== mask[idx]) continue;
          seen[ni] = 1;
          stack.push([nx, ny]);
        }
      }
      if (maxX - minX + 1 < 16 || maxY - minY + 1 < 8) continue;

      const rowWidth = (yy) => {
        let lo = -1;
        let hi = -1;
        for (let xx = minX; xx <= maxX; xx += 1) {
          if (mask[yy * width + xx] === mask[idx]) {
            if (lo === -1) lo = xx;
            hi = xx;
          }
        }
        return lo === -1 ? 0 : hi - lo + 1;
      };

      const widths = [];
      for (let yy = minY; yy <= maxY; yy += 1) widths.push(rowWidth(yy));
      const widest = Math.max(...widths);

      // the plate is the run of rows at full width; anything outside it is the tail
      const bodyRows = widths.map((w) => w >= widest * 0.75);
      const firstBody = bodyRows.indexOf(true);
      const lastBody = bodyRows.lastIndexOf(true);

      const above = firstBody; // rows before the plate
      const below = widths.length - 1 - lastBody; // rows after the plate
      const apexAtTop = above >= 3 && below <= 1;
      const apexAtBottom = below >= 3 && above <= 1;

      out.push({
        side,
        at: { x: Math.round((minX + maxX) / 2), y: maxY },
        width: maxX - minX + 1,
        height: maxY - minY + 1,
        widest,
        above,
        below,
        apexAtTop,
        apexAtBottom,
        ok: side === "BUY" ? apexAtTop : apexAtBottom,
      });
    }
  }
  return out;
});

const el = await page.$("[aria-label='Price chart']");
await el.screenshot({ path: `shots/labels-orientation${tf ? `-${tf}` : ""}.png` });

let pass = 0;
for (const label of result) {
  const apex = label.apexAtBottom
    ? "apex BOTTOM (points down)"
    : label.apexAtTop
      ? "apex TOP (points up)"
      : "no tail detected";
  console.log(
    `${label.side.padEnd(4)} ${String(label.width).padStart(2)}x${label.height}  tail rows above:${label.above} below:${label.below} (plate ${label.widest})  ${apex}  ${label.ok ? "PASS" : "FAIL"}`,
  );
  if (label.ok) pass += 1;
}
console.log(`\n${pass}/${result.length} labels point the requested way`);
await browser.close();
