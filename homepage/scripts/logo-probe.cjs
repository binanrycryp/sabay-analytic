const sharp = require('sharp');
const path = require('path');
const f = path.join(__dirname, '..', 'shots', 'new-logo-source.png');
(async () => {
  const meta = await sharp(f).metadata();
  console.log('meta', meta.width, meta.height, 'channels', meta.channels, 'hasAlpha', meta.hasAlpha, 'alphaMin?', meta.alpha);
  const { data, info } = await sharp(f).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const W = info.width, H = info.height, C = info.channels;
  const px = (x,y) => { const i=(y*W+x)*C; return [data[i],data[i+1],data[i+2],data[i+3]]; };
  const pts = [[0,0],[W-1,0],[0,H-1],[W-1,H-1],[Math.floor(W/2),2],[2,Math.floor(H/2)],[Math.floor(W*0.5),Math.floor(H*0.5)]];
  for (const p of pts) console.log('px', p, px(p[0],p[1]));
  // alpha histogram
  let aMin=255,aMax=0, transparent=0;
  for (let i=3;i<data.length;i+=C){ const a=data[i]; if(a<aMin)aMin=a; if(a>aMax)aMax=a; if(a<250)transparent++; }
  console.log('alpha min/max', aMin, aMax, 'nonOpaquePx', transparent);
})();
