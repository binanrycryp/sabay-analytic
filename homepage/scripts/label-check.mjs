/**
 * Verifies the Pine-style BUY/SELL labels on the live chart canvas.
 *
 *  1. labels are painted at all (green plates, red plates, white text)
 *  2. the plate colour matches the side it belongs to
 *  3. BUY tails point down, SELL tails point up
 *  4. labels stay attached to their candles across zoom, scroll and resize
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
page.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));

await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 6 });
await page.type('input[type="password"]', PASSWORD, { delay: 6 });
await Promise.all([
  page.waitForNavigation({ waitUntil: "networkidle2", timeout: 45000 }).catch(() => {}),
  page.click('button[type="submit"]'),
]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(3800);

/** Read the chart canvas and locate each plate + its tail. */
const inspect = () =>
  page.evaluate(() => {
    const holder = document.querySelector("[aria-label='Price chart']");
    const canvases = [...(holder?.querySelectorAll("canvas") || [])];
    if (canvases.length === 0) return { error: "no canvas" };
    const canvas = canvases[0];

    const copy = document.createElement("canvas");
    copy.width = canvas.width;
    copy.height = canvas.height;
    const ctx = copy.getContext("2d");
    for (const layer of canvases) ctx.drawImage(layer, 0, 0);
    const { data, width, height } = ctx.getImageData(0, 0, copy.width, copy.height);

    const at = (x, y) => {
      const i = (y * width + x) * 4;
      return { r: data[i], g: data[i + 1], b: data[i + 2], a: data[i + 3] };
    };
    // the label colours are unique on the chart: candle bodies use #35c79a and
    // #f0656f, the plates use #26a269 and #cc2f3a
    const near = (p, r, g, b, tol = 8) =>
      p.a > 200 && Math.abs(p.r - r) <= tol && Math.abs(p.g - g) <= tol && Math.abs(p.b - b) <= tol;
    const isGreenPlate = (p) => near(p, 38, 162, 105);
    const isRedPlate = (p) => near(p, 204, 47, 58);
    const isWhite = (p) => p.a > 200 && p.r > 225 && p.g > 225 && p.b > 225;

    // connected components over the plate colours: the white caption sits
    // inside the plate, so the plate still forms one blob around it
    const mask = new Uint8Array(width * height);
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const p = at(x, y);
        mask[y * width + x] = isGreenPlate(p) ? 1 : isRedPlate(p) ? 2 : 0;
      }
    }

    const seen = new Uint8Array(width * height);
    const labels = [];
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const idx = y * width + x;
        if (!mask[idx] || seen[idx]) continue;
        const side = mask[idx] === 1 ? "BUY" : "SELL";
        const stack = [[x, y]];
        seen[idx] = 1;
        let minX = x, maxX = x, minY = y, maxY = y, count = 0;
        while (stack.length) {
          const [cx, cy] = stack.pop();
          count += 1;
          if (cx < minX) minX = cx;
          if (cx > maxX) maxX = cx;
          if (cy < minY) minY = cy;
          if (cy > maxY) maxY = cy;
          for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
            const nx = cx + dx;
            const ny = cy + dy;
            if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
            const nIdx = ny * width + nx;
            if (seen[nIdx] || mask[nIdx] !== mask[idx]) continue;
            seen[nIdx] = 1;
            stack.push([nx, ny]);
          }
        }
        const w = maxX - minX + 1;
        const h = maxY - minY + 1;
        if (w < 16 || h < 8 || count < 60) continue;

        const cx = Math.round((minX + maxX) / 2);

        // the tail is part of the same blob, so measure the row profile: on a
        // BUY the bottom row is a narrow tip, on a SELL the top row is
        let widest = 0;
        const rowWidth = (yy) => {
          let lo = -1;
          let hi = -1;
          for (let xx = minX; xx <= maxX; xx += 1) {
            const m = mask[yy * width + xx];
            if (m === mask[idx]) {
              if (lo === -1) lo = xx;
              hi = xx;
            }
          }
          return lo === -1 ? 0 : hi - lo + 1;
        };
        for (let yy = minY; yy <= maxY; yy += 1) widest = Math.max(widest, rowWidth(yy));
        const edge = side === "BUY" ? rowWidth(maxY) : rowWidth(minY);
        const tail = edge > 0 && edge <= widest * 0.62;

        // anchoring: the nearest candle pixel beyond the tail side
        const isCandle = (p) =>
          p.a > 200 &&
          ((Math.abs(p.r - 53) <= 26 && Math.abs(p.g - 199) <= 26 && Math.abs(p.b - 154) <= 26) ||
            (Math.abs(p.r - 240) <= 26 && Math.abs(p.g - 101) <= 26 && Math.abs(p.b - 111) <= 26) ||
            (Math.abs(p.r - 63) <= 26 && Math.abs(p.g - 169) <= 26 && Math.abs(p.b - 122) <= 26) ||
            (Math.abs(p.r - 195) <= 26 && Math.abs(p.g - 87) <= 26 && Math.abs(p.b - 78) <= 26));
        let anchorDistance = null;
        for (let d = 1; d <= 26; d += 1) {
          const yy = side === "BUY" ? minY - d : maxY + d;
          if (yy < 0 || yy >= height) break;
          let hit = false;
          for (let dx = -10; dx <= 10; dx += 1) {
            const xx = cx + dx;
            if (xx < 0 || xx >= width) continue;
            if (isCandle(at(xx, yy))) {
              hit = true;
              break;
            }
          }
          if (hit) {
            anchorDistance = d;
            break;
          }
        }

        let caption = 0;
        for (let yy = minY; yy <= maxY; yy += 1) {
          for (let xx = minX; xx <= maxX; xx += 1) if (isWhite(at(xx, yy))) caption += 1;
        }

        labels.push({
          side,
          cx,
          top: minY,
          bottom: maxY,
          width: w,
          height: h,
          pixels: count,
          captionPixels: caption,
          tail,
          anchorDistance,
        });
      }
    }

    return {
      width,
      height,
      labels,
      ratio: canvas.width / canvas.getBoundingClientRect().width,
    };
  });

const first = await inspect();
const findAnchor = (labels) => labels[0] && { x: labels[0].cx, side: labels[0].side };

const zoomIn = async () => {
  const box = await page.evaluate(() => {
    const el = document.querySelector("[aria-label='Price chart']");
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.move(box.x, box.y);
  for (let i = 0; i < 4; i += 1) {
    await page.mouse.wheel({ deltaY: -180 });
    await sleep(180);
  }
  await sleep(700);
};

const scrollChart = async () => {
  const box = await page.evaluate(() => {
    const el = document.querySelector("[aria-label='Price chart']");
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  });
  await page.mouse.move(box.x, box.y);
  await page.mouse.down();
  await page.mouse.move(box.x - 260, box.y, { steps: 12 });
  await page.mouse.up();
  await sleep(700);
};

const shot = async (name) => {
  const el = await page.$("[aria-label='Price chart']");
  await el.screenshot({ path: `shots/labels-${name}.png` });
};

await shot("before");
await zoomIn();
const zoomed = await inspect();
await shot("zoomed");
await scrollChart();
const scrolled = await inspect();
await shot("scrolled");

await page.setViewport({ width: 1120, height: 820 });
await sleep(900);
const resized = await inspect();
await shot("resized");

// timeframe switch must rebuild the series and keep the labels glued
await page.setViewport({ width: 1440, height: 900 });
await sleep(400);
const tf = await page.evaluate(() => {
  const buttons = [...document.querySelectorAll("button")];
  const oneHour = buttons.find((b) => /^1h$/i.test(b.textContent?.trim() || ""));
  oneHour?.click();
  return Boolean(oneHour);
});
await sleep(3600);
const switched = await inspect();
await shot("tf-1h");

const report = {
  first,
  zoomed,
  scrolled,
  resized,
  switched,
  switchedTf: tf,
  errors: errors.slice(0, 3),
};
console.log(JSON.stringify(report, (k, v) => (k === "first" || k === "zoomed" || k === "scrolled" || k === "resized" || k === "switched" ? v : v), 2));
await browser.close();
