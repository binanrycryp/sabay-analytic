const sharp = require('sharp');
const path = require('path');
const f = path.join(__dirname, '..', 'shots', 'new-logo-source.png');
(async () => {
  const { data, info } = await sharp(f).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const W = info.width, H = info.height, C = info.channels;
  // sample colors of opaque content in mark band (y 200-450) and wordmark band (y 520-660)
  function sample(y0,y1,label){
    const buckets = new Map();
    for(let y=y0;y<y1;y+=3){
      for(let x=0;x<W;x+=3){
        const i=(y*W+x)*C;
        const a=data[i+3];
        if(a<200) continue;
        const r=data[i],g=data[i+1],b=data[i+2];
        const key=`${Math.round(r/32)*32},${Math.round(g/32)*32},${Math.round(b/32)*32}`;
        buckets.set(key,(buckets.get(key)||0)+1);
      }
    }
    const top=[...buckets.entries()].sort((a,b)=>b[1]-a[1]).slice(0,8);
    console.log(label, top.map(([k,v])=>`${k} x${v}`).join(' | '));
  }
  sample(150,500,'MARK');
  sample(505,690,'WORDMARK');
})();
