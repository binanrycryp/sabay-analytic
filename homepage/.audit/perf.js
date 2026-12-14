(function(){
  return new Promise(function(resolve){
    var s=document.querySelector('#showcase');
    if(!s) return resolve(JSON.stringify({error:'no showcase'}));
    var top=s.getBoundingClientRect().top + window.scrollY;
    var span=s.getBoundingClientRect().height - innerHeight;
    var frames=[], longTasks=0;
    var po;
    try {
      po=new PerformanceObserver(function(list){ longTasks += list.getEntries().length; });
      po.observe({entryTypes:['longtask']});
    } catch(e){}
    var start=performance.now(), last=start, i=0;
    var steps=90;
    function tick(now){
      frames.push(now-last); last=now;
      i++;
      window.scrollTo(0, top + (span*(i/steps)));
      if(i<steps) requestAnimationFrame(tick);
      else {
        setTimeout(function(){
          if(po) po.disconnect();
          var sorted=frames.slice(5).sort(function(a,b){return a-b;});
          var med=sorted[Math.floor(sorted.length/2)]||0;
          var p95=sorted[Math.floor(sorted.length*0.95)]||0;
          resolve(JSON.stringify({
            frames:sorted.length,
            medianMs:+med.toFixed(1),
            p95Ms:+p95.toFixed(1),
            worstMs:+(sorted[sorted.length-1]||0).toFixed(1),
            longTasks:longTasks,
            scrollSpan:Math.round(span)
          }));
        }, 300);
      }
    }
    requestAnimationFrame(tick);
  });
})()
