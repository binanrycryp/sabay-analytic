const sharp = require('sharp');
const path = 'public/brand/sabay-emblem-source.png';

(async () => {
  const img = await sharp(p).raw().ensureAlpha().toBuffer({ resolveWithObject: true });
})().catch(e=>{});
