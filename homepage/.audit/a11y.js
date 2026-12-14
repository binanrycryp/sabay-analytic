(function(){
  function name(el){
    var t=(el.innerText||el.textContent||'').trim();
    if(t) return t;
    var a=el.getAttribute('aria-label')||el.getAttribute('title')||el.getAttribute('alt');
    if(a) return a;
    var lab=el.getAttribute('aria-labelledby');
    if(lab){var n=document.getElementById(lab); if(n) return (n.textContent||'').trim();}
    return '';
  }
  var out={url:location.pathname, theme:document.documentElement.dataset.theme, issues:[]};
  var add=(k,msg,detail)=>out.issues.push({k:k,msg:msg,d:(detail||'').slice(0,90)});

  if(!document.documentElement.lang) add('lang','html has no lang');
  if(!document.querySelector('main')) add('main','no <main> landmark');
  if(!document.title||document.title.length<3) add('title','no document title');

  // heading order
  var hs=[...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(h=>h.getBoundingClientRect().height>0);
  var h1s=hs.filter(h=>h.tagName==='H1');
  if(h1s.length===0) add('h1','page has no visible h1');
  if(h1s.length>1) add('h1','multiple h1: '+h1s.length);
  var prev=0;
  hs.forEach(function(h){
    var lvl=+h.tagName[1];
    if(prev && lvl-prev>1) add('heading-jump','h'+prev+' -> h'+lvl, (h.textContent||'').trim());
    prev=lvl;
  });

  // interactive names + target size + tabindex
  var interactive=[...document.querySelectorAll('a[href],button,input,select,textarea,[role="button"],[role="tab"],[role="link"],[tabindex]')];
  interactive.forEach(function(el){
    var r=el.getBoundingClientRect();
    if(r.width===0&&r.height===0) return;
    var cs=getComputedStyle(el);
    if(cs.visibility==='hidden'||cs.display==='none') return;
    if(el.tagName==='INPUT'&&el.type==='hidden') return;
    var tag=el.tagName.toLowerCase();
    if((tag==='a'||tag==='button'||el.getAttribute('role')==='button')&&!name(el))
      add('name',tag+' has no accessible name', el.className||'');
    if(el.tabIndex>0) add('tabindex','positive tabindex '+el.tabIndex, el.className||'');
    if(r.width<24||r.height<24)
      add('target',tag+' target '+Math.round(r.width)+'x'+Math.round(r.height), (name(el)||el.className||'').slice(0,40));
    // focus indicator
    var hasOutline=cs.outlineStyle!=='none'&&parseFloat(cs.outlineWidth)>0;
    if(el.matches('[data-focus-check]')&&!hasOutline) add('focus','no default focus ring', el.className||'');
  });

  // form fields without a label
  document.querySelectorAll('input:not([type=hidden]),select,textarea').forEach(function(el){
    var id=el.id;
    var hasLabel = (id&&document.querySelector('label[for="'+id+'"]')) ||
                   el.closest('label') ||
                   el.getAttribute('aria-label') ||
                   (el.getAttribute('aria-labelledby')&&document.getElementById(el.getAttribute('aria-labelledby')));
    if(!hasLabel) add('label',(el.type||el.tagName)+' input without label', (el.getAttribute('placeholder')||el.className||'').slice(0,40));
  });

  // duplicate ids
  var ids={};
  document.querySelectorAll('[id]').forEach(function(el){ ids[el.id]=(ids[el.id]||0)+1; });
  Object.keys(ids).forEach(function(k){ if(ids[k]>1) add('dupe-id','duplicate id '+k,'x'+ids[k]); });

  // focusable inside aria-hidden
  document.querySelectorAll('[aria-hidden="true"]').forEach(function(h){
    if(h.querySelector('a[href],button,input,select,textarea,[tabindex]:not([tabindex="-1"])'))
      add('aria-hidden','focusable inside aria-hidden', h.className||'');
  });

  // svg without aria-hidden or title (decorative should be hidden)
  var svgs=[...document.querySelectorAll('svg')];
  var unnamed=svgs.filter(function(s){ return s.getAttribute('aria-hidden')!=='true' && !s.getAttribute('aria-label') && !s.querySelector('title') && s.getAttribute('role')!=='img'; });
  if(unnamed.length>6) add('svg', unnamed.length+' svg without aria-hidden/title', '');

  return JSON.stringify(out);
})()
