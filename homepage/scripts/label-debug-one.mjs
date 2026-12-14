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
await sleep(5000);

const info = await page.evaluate(() => {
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
  const isRed = (p) => p.a > 200 && Math.abs(p.r - 204) <= 8 && Math.abs(p.g - 47) <= 8 && Math.abs(p.b - 58) <= 8;
  const isCandleRed = (p) => p.a > 200 && Math.abs(p.r - 240) <= 12 && Math.abs(p.g - 101) <= 12 && Math.abs(p.b - 111) <= 12;
  const isCandleGreen = (p) => p.a > 200 && Math.abs(p.r - 53) <= 12 && Math.abs(p.g - 199) <= 12 && Math.abs(p.b - 154) <= 12;

  // list every red plate blob with its box, plus what sits directly above it
  const seen = new Uint8Array(width * height);
  const blobs = [];
  for (let y = 0; y < height; y += 1)
    for (let x = 0; x < width; x += 1) {
      const i = y * width + x;
      if (!isRed(at(x, y)) || seen[i]) continue;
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
          if (seen[ni] || !isRed(at(nx, ny))) continue;
          seen[ni] = 1;
          stack.push([nx, ny]);
        }
      }
      if (maxX - minX + 1 < 16) continue;
      const cx = Math.round((minX + maxX) / 2);
      const above = [];
      for (let d = 1; d <= 10; d += 1) {
        const p = at(cx, Math.max(0, minY - d));
        above.push(`${d}:${isRed(p) ? "plate" : isCandleRed(p) ? "candleRed" : isCandleGreen(p) ? "candleGreen" : p.a === 0 ? "empty" : "other"}`);
      }
      blobs.push({ x: cx, top: minY, bottom: maxY, h: maxY - minY + 1, w: maxX - minX + 1, above });
    }
  return { blobs, size: { width, height } };
});

console.log(JSON.stringify(info, null, 1));
await browser.close();
