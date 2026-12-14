/**
 * Crops a zoomed strip around the first BUY and the first SELL label so the
 * tail can be inspected at 4x, and measures the gap between the tail tip and
 * the nearest candle pixel.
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
  defaultViewport: { width: 1440, height: 900, deviceScaleFactor: 2 },
});
const page = await browser.newPage();
await page.goto(`${BASE}/login`, { waitUntil: "networkidle2" });
await page.type('input[type="email"]', EMAIL, { delay: 4 });
await page.type('input[type="password"]', PASSWORD, { delay: 4 });
await Promise.all([page.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), page.click('button[type="submit"]')]);
await page.goto(`${BASE}/terminal`, { waitUntil: "networkidle2" });
await sleep(5000);

const boxes = await page.evaluate(() => {
  const holder = document.querySelector("[aria-label='Price chart']");
  const layers = [...holder.querySelectorAll("canvas")];
  const base = layers[0];
  const copy = document.createElement("canvas");
  copy.width = base.width;
  copy.height = base.height;
  const ctx = copy.getContext("2d");
  for (const l of layers) ctx.drawImage(l, 0, 0);
  const { data, width, height } = ctx.getImageData(0, 0, copy.width, copy.height);

  const at = (x, y) => {
    const i = (y * width + x) * 4;
    return { r: data[i], g: data[i + 1], b: data[i + 2], a: data[i + 3] };
  };
  const near = (p, r, g, b, tol = 10) =>
    p.a > 200 && Math.abs(p.r - r) <= tol && Math.abs(p.g - g) <= tol && Math.abs(p.b - b) <= tol;
  const isPlate = (p) => near(p, 38, 162, 105) || near(p, 204, 47, 58);
  const isCandle = (p) =>
    p.a > 200 &&
    ((Math.abs(p.r - 53) <= 22 && Math.abs(p.g - 199) <= 22 && Math.abs(p.b - 154) <= 22) ||
      (Math.abs(p.r - 240) <= 22 && Math.abs(p.g - 101) <= 22 && Math.abs(p.b - 111) <= 22) ||
      (Math.abs(p.r - 63) <= 22 && Math.abs(p.g - 169) <= 22 && Math.abs(p.b - 122) <= 22) ||
      (Math.abs(p.r - 195) <= 22 && Math.abs(p.g - 87) <= 22 && Math.abs(p.b - 78) <= 22));

  const seen = new Uint8Array(width * height);
  const out = [];
  for (let y = 0; y < height; y += 1)
    for (let x = 0; x < width; x += 1) {
      const i = y * width + x;
      if (!isPlate(at(x, y)) || seen[i]) continue;
      const stack = [[x, y]];
      seen[i] = 1;
      let minX = x, maxX = x, minY = y, maxY = y;
      while (stack.length) {
        const [cx, cy] = stack.pop();
        minX = Math.min(minX, cx);
        maxX = Math.max(maxX, cx);
        minY = Math.min(minY, cy);
        maxY = Math.max(maxY, cy);
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const nx = cx + dx;
          const ny = cy + dy;
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
          const ni = ny * width + nx;
          if (seen[ni] || !isPlate(at(nx, ny))) continue;
          seen[ni] = 1;
          stack.push([nx, ny]);
        }
      }
      if (maxX - minX + 1 < 16 || maxY - minY + 1 < 8) continue;

      const centre = Math.round((minX + maxX) / 2);
      const isBuy = near(at(centre, minY + 3), 38, 162, 105);
      // walk from the tail side toward the candle
      let gapToCandle = null;
      for (let d = 1; d <= 24; d += 1) {
        const yy = isBuy ? minY - d : maxY + d;
        if (yy < 0 || yy >= height) break;
        let hit = false;
        for (let dx = -12; dx <= 12; dx += 1) {
          const xx = centre + dx;
          if (xx < 0 || xx >= width) continue;
          if (isCandle(at(xx, yy))) {
            hit = true;
            break;
          }
        }
        if (hit) {
          gapToCandle = d;
          break;
        }
      }

      out.push({
        side: isBuy ? "BUY" : "SELL",
        minX,
        maxX,
        minY,
        maxY,
        width: maxX - minX + 1,
        height: maxY - minY + 1,
        gapToCandle,
      });
    }
  return { boxes: out, canvas: { width, height } };
});

const holder = await page.$("[aria-label='Price chart']");
const rect = await holder.boundingBox();
// device pixels per CSS pixel for the chart canvas itself
const scale = await page.evaluate(() => {
  const c = document.querySelector("[aria-label='Price chart'] canvas");
  return c.width / c.getBoundingClientRect().width;
});

const firstBuy = boxes.boxes.find((b) => b.side === "BUY");
const firstSell = boxes.boxes.find((b) => b.side === "SELL");

for (const [name, box] of [
  ["buy", firstBuy],
  ["sell", firstSell],
]) {
  if (!box) continue;
  const pad = 26;
  await page.screenshot({
    path: `shots/label-zoom-${name}.png`,
    clip: {
      x: Math.max(0, rect.x + (box.minX - pad) / scale),
      y: Math.max(0, rect.y + (box.minY - pad) / scale),
      width: (box.width + pad * 2) / scale,
      height: (box.height + pad * 2) / scale,
    },
  });
}

console.log(
  JSON.stringify(
    {
      boxes: boxes.boxes.map((b) => ({
        side: b.side,
        size: `${b.width}x${b.height}`,
        gapToCandle: b.gapToCandle,
      })),
      dpr: scale,
    },
    null,
    1,
  ),
);
await browser.close();
