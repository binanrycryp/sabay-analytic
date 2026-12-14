(function(){
  // Horizontal overflow that a user can actually reach: body has
  // overflow-x: clip, so a large scrollWidth with scrollX stuck at 0 is not a
  // defect. This test asks whether the page can be scrolled sideways at all.
  var de=document.documentElement;
  var before=window.scrollX;
  window.scrollTo(200,window.scrollY);
  var reached=window.scrollX;
  window.scrollTo(before,window.scrollY);
  return JSON.stringify({
    vw:de.clientWidth,
    scrollW:de.scrollWidth,
    canScrollX:reached>0,
    overflowPx:Math.max(0,de.scrollWidth-de.clientWidth)
  });
})()
