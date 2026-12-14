(function(){
  // Resolve ANY CSS color (rgb, oklab, color-mix, lab) to sRGB + alpha by
  // painting it over black and over white. Regex parsing of oklab strings is
  // what produced false positives in the first pass.
  var cv=document.createElement('canvas');cv.width=cv.height=1;
  var cx=cv.getContext('2d',{willReadFrequently:true});
  function over(col,base){
    cx.fillStyle=base;cx.fillRect(0,0,1,1);
    cx.fillStyle=col;cx.fillRect(0,0,1,1);
    var d=cx.getImageData(0,0,1,1).data;return [d[0],d[1],d[2]];
  }
  function resolve(col){
    var b=over(col,'#000'), w=over(col,'#fff');
    var a=1-((w[0]-b[0])+(w[1]-b[1])+(w[2]-b[2]))/(3*255);
    if(a<0.004) return {r:0,g:0,b:0,a:0};
    return {r:b[0]/a,g:b[1]/a,b:b[2]/a,a:a};
  }
  function lum(c){var f=function(v){v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)};return 0.2126*f(c.r)+0.7152*f(c.g)+0.0722*f(c.b);}
  function ratio(a,b){var L1=lum(a),L2=lum(b);if(L1<L2){var t=L1;L1=L2;L2=t;}return (L1+0.05)/(L2+0.05);}
  function blend(fg,bg){return {r:fg.r*fg.a+bg.r*(1-fg.a),g:fg.g*fg.a+bg.g*(1-fg.a),b:fg.b*fg.a+bg.b*(1-fg.a),a:1};}
  // A gradient or image card paints colour that background-color does not
  // report, so contrast measured against the page behind it would be a false
  // positive. Those nodes are skipped and counted separately.
  var gradientAncestors=[];
  function effBg(el){
    var stack=[],n=el;
    while(n&&n.nodeType===1){
      var cs2=getComputedStyle(n);
      if(cs2.backgroundImage&&cs2.backgroundImage!=='none'&&n!==el.parentElement) gradientAncestors.push(n);
      var b=resolve(cs2.backgroundColor);
      if(b.a>0.002) stack.push(b);
      if(b.a>0.98) break;
      n=n.parentElement;
    }
    var out=resolve(getComputedStyle(document.body).backgroundColor);
    if(out.a<0.98) out={r:255,g:255,b:255,a:1};
    for(var i=stack.length-1;i>=0;i--) out=blend(stack[i],out);
    return out;
  }
  var bad=[],seen={},skipped=0;
  var list=document.querySelectorAll('body *');
  for(var i=0;i<list.length;i++){
    var el=list[i];
    if(el.childElementCount) continue;
    var t=(el.textContent||'').trim();
    if(t.length<2) continue;
    var cs=getComputedStyle(el);
    if(cs.visibility==='hidden'||cs.display==='none'||+cs.opacity<0.5) continue;
    var rect=el.getBoundingClientRect();
    if(rect.width<2||rect.height<2) continue;
    var fg=resolve(cs.color); if(fg.a<0.01) continue;
    gradientAncestors.length=0;
    var bg=effBg(el);
    if(gradientAncestors.length) { skipped++; continue; }
    var f=blend(fg,bg);
    var cr=ratio(f,bg);
    if(cr>=2.2) continue;
    var key=cs.color+'|'+Math.round(bg.r)+','+Math.round(bg.g)+','+Math.round(bg.b);
    if(seen[key]){seen[key]++;continue;}
    seen[key]=1;
    bad.push({t:t.slice(0,42),fg:cs.color,bg:'rgb('+Math.round(bg.r)+','+Math.round(bg.g)+','+Math.round(bg.b)+')',cr:Math.round(cr*100)/100,cls:(el.className&&el.className.toString()||'').slice(0,90)});
  }
  return JSON.stringify({theme:document.documentElement.dataset.theme,url:location.pathname,count:bad.length,skipped:skipped,samples:bad.slice(0,15)});
})()
