/* Header and filter rows follow the very same horizontal scroll as the cells.
   The native scroll timeline stays on the compositor; the immediate capture
   listener is the equivalent fallback for browsers without that CSS feature. */
(function(root) {
  'use strict';
  function offsets(fixedWidth,scrollLeft,scrollWidth,clientWidth) {
    const fixed=Math.max(0,Number(fixedWidth)||0);
    const range=Math.max(0,(Number(scrollWidth)||0)-(Number(clientWidth)||0));
    const left=Math.min(range,Math.max(0,Number(scrollLeft)||0));
    return {start:-fixed,end:-(fixed+range),current:-(fixed+left)};
  }
  if(typeof module==='object'&&module.exports) {
    module.exports={offsets};return;
  }
  const nativeTimeline=CSS.supports('animation-timeline','--rota-table-x')&&
    CSS.supports('timeline-scope','--rota-table-x')&&CSS.supports('animation-duration','auto');
  let installed=null,release=()=>{},installFrame=0;
  function install() {
    installFrame=0;
    const table=document.querySelector('.sidenav-layout #line-table');
    if(table===installed)return;
    release();installed=table;
    if(!table)return;
    let frame=0,body=null;
    function updateOffset() {
      if(!body)return;
      const inner=table.querySelector('.dash-spreadsheet-inner');
      const fixed=table.querySelector('.cell-0-0');
      if(!inner||!fixed)return;
      const values=offsets(parseFloat(fixed.style.width)||fixed.getBoundingClientRect().width,
        body.scrollLeft,body.scrollWidth,body.clientWidth);
      for(const [name,value] of Object.entries({start:values.start,end:values.end,current:values.current})) {
        const key='--table-header-'+name,px=value+'px';
        if(inner.style.getPropertyValue(key)!==px)inner.style.setProperty(key,px);
      }
      inner.dataset.tableAligned='true';
    }
    const onScroll=()=>{if(!nativeTimeline)updateOffset();};
    const resize=new ResizeObserver(()=>schedule());
    function measure() {
      frame=0;
      const next=table.querySelector('.dt-table-container__row-1');
      if(next!==body) {
        if(body){body.removeEventListener('scroll',onScroll,true);resize.unobserve(body);}
        body=next;
        if(body){body.addEventListener('scroll',onScroll,{capture:true,passive:true});resize.observe(body);}
      }
      updateOffset();
    }
    function schedule(){if(!frame)frame=requestAnimationFrame(measure);}
    resize.observe(table);
    const mutation=new MutationObserver(schedule);
    mutation.observe(table,{childList:true,subtree:true});
    measure();
    release=()=>{
      cancelAnimationFrame(frame);mutation.disconnect();resize.disconnect();
      if(body)body.removeEventListener('scroll',onScroll,true);
    };
  }
  new MutationObserver(()=>{if(!installFrame)installFrame=requestAnimationFrame(install);})
    .observe(document.documentElement,{childList:true,subtree:true});
  install();
})(typeof window==='undefined'?globalThis:window);
