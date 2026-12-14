const sharp = require("sharp");
const fs = require("fs");

const SRC = "C:/Users/ASUS/sabay/Neon Sabay Analytics Emblem.png";
const OUT = "public/brand";

(async () => {
  fs.mkdirSync(OUT, { recursive: true });

  // 1) Trim to alpha content
  const trimmedBuf = await sharp(SRC).trim({ threshold: 10 }).png().toBuffer();
  const tm = await sharp(trimmedBuf).metadata();
  const W = tm.width, H = tm.height;
  console.log("content", W, H);

  // 2) Row profile on the trimmed image to find the gap between mark and wordmark
  const { data, info } = await sharp(trimmedBuf).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const ch = info.channels;
  const rowHits = new Array(H).fill(0);
  for (let y = 0; y < H; y++) {
    let count = 0;
    for (let x = 0; x < W; x++) {
      if (data[(y * W + x) * ch + 3] > 12) count++;
    }
    rowHits[y] = count;
  }
  // find largest empty band after the mark (first 10%..80%)
  let best = { start: -1, len: 0, cur: -1 };
  for (let y = 0; y < H; y++) {
    if (rowHits[y] === 0) {
      if (best.cur < 0) best.cur = y;
    } else {
      if (best.cur >= 0) {
        const len = y - best.cur;
        if (len > best.len && best.cur > H * 0.15 && y < H * 0.85) best = { start: best.cur, len, cur: -1 };
      }
      best.cur = -1;
    }
  }
  console.log("largest gap", best);

  const splitY = best.start >= 0 ? best.start : Math.round(H * 0.55);

  // 3) Full lockup -> web sizes (transparent)
  for (const w of [1024, 768, 512]) {
    await sharp(trimmedBuf).resize({ width: w }).png().toFile(`${OUT}/sabay-lockup-${w}.png`);
  }

  // 4) Mark only = top slice
  const markBuf = await sharp(trimmedBuf)
    .extract({ left: 0, top: 0, width: W, height: splitY })
    .trim({ threshold: 10 })
    .png()
    .toBuffer();
  const mm = await sharp(markBuf).metadata();
  console.log("mark", mm.width, mm.height);

  // Square the mark on a transparent box so it can sit in a round/square plate
  const side = Math.max(mm.width, mm.height);
  const markSquare = await sharp({
    create: { width: side, height: side, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } },
  })
    .composite([{ input: markBuf, gravity: "center" }])
    .png()
    .toBuffer();

  for (const s of [256, 128, 64]) {
    await sharp(markSquare).resize({ width: s, height: s, fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } }).png().toFile(`${OUT}/sabay-mark-${s}.png`);
  }

  // 5) Favicon: dark rounded plate with the mark centred
  const favSize = 64;
  const plate = Buffer.from(
    `<svg width="${favSize}" height="${favSize}" xmlns="http://www.w3.org/2000/svg">
       <rect width="${favSize}" height="${favSize}" rx="16" fill="#0a0c10"/>
       <rect x="0.5" y="0.5" width="${favSize - 1}" height="${favSize - 1}" rx="15.5" fill="none" stroke="#d9be86" stroke-opacity="0.28"/>
     </svg>`
  );
  const mark64 = await sharp(markSquare).resize({ width: 46, height: 46, fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } }).png().toBuffer();
  await sharp(plate)
    .composite([{ input: mark64, gravity: "center" }])
    .png()
    .toFile("public/icon.png");
  // also 32 for good measure
  await sharp("public/icon.png").resize(32).png().toFile("public/favicon-32.png");
  await sharp("public/icon.png").resize(180).png().toFile("public/apple-icon.png");

  // metadata json
  fs.writeFileSync(`${OUT}/manifest.json`, JSON.stringify({ lockup: { w: W, h: H }, mark: { w: mm.width, h: mm.height, splitY } }, null, 2));
  console.log("done");
})().catch((e) => { console.error(e); process.exit(1); });
