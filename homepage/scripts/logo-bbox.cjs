const sharp = require('sharp');
const path = require('path');
const f = path.join(__dirname, '..', 'shots', 'new-logo-source.png');
(async () => {
  const { data, info } = await sharp(f).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const W = info.width, H = info.height, C = info.channels;
  const a = (x,y)=>data[(y*W+x)*C+3];
  function bbox(y0,y1,x0,x1,thr=8){
    let top=-1,bot=-1,left=-1,right=-1;
    for(let y=y0;y<y1;y++){ for(let x=x0;x<x1;x++){ if(a(x,y)>thr){ if(top<0)top=y; bot=y; if(left<0||x<left)left=x; if(x>right)right=x; } } }
    return {top,bot,left,right,w:right-left+1,h:bot-top+1};
  }
  // find the split row between mark and wordmark by scanning 450..560
  const rows=[];
  for(let y=440;y<560;y++){ let c=0; for(let x=0;x<W;x++) if(a(x,y)>200)c++; rows.push([y,c]); }
  console.log('gap scan 440-560:', rows.map(([y,c])=>`${y}:${c}`).join(' '));
  console.log('MARK   ', bbox(80, 505, 0, W));
  console.log('WORDMK ', bbox(505, 760, 0, W));
  console.log('FULL   ', bbox(0, H, 0, W));
  console.log('SABAY  ', bbox(505, 625, 0, W));
  console.log('ANALYT ', bbox(625, 760, 0, W));
})();
