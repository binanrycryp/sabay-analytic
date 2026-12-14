const sharp = require('sharp');
const path = require('path');
const f = path.join(__dirname, '..', 'shots', 'new-logo-source.png');
(async () => {
  const { data, info } = await sharp(f).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const W = info.width, H = info.height, C = info.channels;
  let top=-1,bot=-1,left=-1,right=-1;
  const alphaAt=(x,y)=>data[(y*W+x)*C+3];
  for (let y=0;y<H;y++){
    let any=false;
    for(let x=0;x<W;x++){ if(alphaAt(x,y)>8){ any=true; break; } }
    if(any){ if(top<0)top=y; bot=y; }
  }
  for (let x=0;x<W;x++){
    let any=false;
    for(let y=0;y<H;y++){ if(alphaAt(x,y)>8){ any=true; break; } }
    if(any){ if(left<0)left=x; right=x; }
  }
  console.log('alpha bbox', {top,bot,left,right,w:right-left+1,h:bot-top+1});
  // now detect "opaque" (a>200) bbox for solid content
  let t2=-1,b2=-1,l2=-1,r2=-1;
  for (let y=0;y<H;y++){
    let any=false;
    for(let x=0;x<W;x++){ if(alphaAt(x,y)>200){ any=true; break; } }
    if(any){ if(t2<0)t2=y; b2=y; }
  }
  for (let x=0;x<W;x++){
    let any=false;
    for(let y=0;y<H;y++){ if(alphaAt(x,y)>200){ any=true; break; } }
    if(any){ if(l2<0)l2=x; r2=x; }
  }
  console.log('solid bbox', {t2,b2,l2,r2,w:r2-l2+1,h:b2-t2+1});
  // row profile of solid alpha to see gap between mark and wordmark
  let runs=[], start=-1;
  for(let y=t2;y<=b2;y++){
    let count=0;
    for(let x=0;x<W;x++) if(alphaAt(x,y)>200) count++;
    if(count===0){ if(start<0) start=y; }
    else { if(start>=0){ if(y-start>6) runs.push([start,y-1,y-start]); start=-1; } }
  }
  if(start>=0) runs.push([start,b2,b2-start+1]);
  console.log('empty row runs (alpha>200) len>6:', runs.slice(0,10));
})();
