const sharp = require('sharp');
const path = require('path');
const f = path.join(__dirname, '..', 'shots', 'new-logo-source.png');
(async () => {
  const { data, info } = await sharp(f).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const W = info.width, H = info.height, C = info.channels;
  const a = (x,y)=>data[(y*W+x)*C+3];
  const rows=[];
  for(let y=0;y<H;y++){ let c=0; for(let x=0;x<W;x++) if(a(x,y)>200) c++; rows.push(c); }
  // print compact profile every 10 rows
  let s=[];
  for(let y=0;y<H;y+=10) s.push(`${y}:${rows[y]}`);
  console.log(s.join(' '));
  console.log('--- columns ---');
  const cols=[];
  for(let x=0;x<W;x++){ let c=0; for(let y=0;y<H;y++) if(a(x,y)>200) c++; cols.push(c); }
  let cs=[];
  for(let x=0;x<W;x+=20) cs.push(`${x}:${cols[x]}`);
  console.log(cs.join(' '));
})();
