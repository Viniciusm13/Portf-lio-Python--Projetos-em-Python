/* A visual help overlay above the map, outside the side-panel scroll layout.
   React retains every source node; the transient overlay contains a clone. */
(function(root) {
  'use strict';
  function placement(anchor, column, viewport, contentHeight, limits={}) {
    const gap=12;
    const leftEdge=Math.max(0,limits.left || 0)+gap;
    const rightEdge=viewport.width-gap;
    const topEdge=gap;
    const bottomEdge=Math.min(viewport.height-gap,limits.bottom ?? viewport.height-gap);
    const width=Math.max(0,Math.min(440,rightEdge-leftEdge));
    const maxHeight=Math.max(0,bottomEdge-topEdge);
    const height=Math.min(contentHeight,maxHeight);
    const rightOfCard=column.left+column.width/2<viewport.width/2;
    const preferred=rightOfCard?column.right+gap:column.left-width-gap;
    const left=Math.max(leftEdge,Math.min(preferred,rightEdge-width));
    const top=Math.max(topEdge,Math.min(anchor.top-6,bottomEdge-height));
    return {left,top,width,maxHeight};
  }
  if(typeof module!=='undefined' && module.exports) {
    module.exports={placement}; return;
  }
  const triggerSelector='.source-card-info,.filter-help-info';
  let overlay=null,active=null;
  function hide() {
    active=null;
    if(overlay)overlay.hidden=true;
  }
  function show(button) {
    const heading=button.closest('.source-card-heading,.filter-field,.scene-search');
    const source=heading?.querySelector('.source-card-tooltip,.column-field-description');
    const column=button.closest('.scene-left,.scene-right,#filter-panel');
    if(!source || !column)return;
    if(!overlay) {
      overlay=document.createElement('aside');
      overlay.className='card-help-overlay';
      // The original aria-describedby continues to provide the screen-reader
      // description; the duplicate is only a larger visual presentation.
      overlay.setAttribute('aria-hidden','true');
      document.body.appendChild(overlay);
    }
    const content=source.cloneNode(true);
    content.removeAttribute('id');
    content.removeAttribute('role');
    content.removeAttribute('style');
    content.className='card-help-overlay-content';
    content.querySelectorAll('[id]').forEach(node=>node.removeAttribute('id'));
    const title=document.createElement('strong');
    title.className='card-help-overlay-title';
    title.textContent=heading.querySelector('h2,label')?.textContent || 'Sobre este filtro';
    const hint=document.createElement('small');
    hint.className='card-help-overlay-scroll-hint';
    hint.textContent='Para ver mais, role sobre o ícone de ajuda. No teclado, use as setas.';
    overlay.replaceChildren(title,content,hint);
    overlay.hidden=false;
    overlay.style.visibility='hidden';
    overlay.scrollTop=0;
    const rail=document.querySelector('.central-rail');
    const dock=document.querySelector('.scene-dock');
    const railRight=rail?.getBoundingClientRect().right || 0;
    const dockTop=dock?.getBoundingClientRect().top;
    const limits={left:railRight,bottom: dockTop>24?dockTop-12:innerHeight-12};
    const anchor=button.getBoundingClientRect(),columnBox=column.getBoundingClientRect();
    let next=placement(anchor,columnBox,{width:innerWidth,height:innerHeight},0,limits);
    overlay.style.width=next.width+'px';
    overlay.style.maxHeight=next.maxHeight+'px';
    // The first measurement uses the final width so wrapped paragraphs fit.
    overlay.dataset.overflow='false';
    const natural=overlay.scrollHeight+2;
    overlay.dataset.overflow=String(natural>next.maxHeight);
    next=placement(anchor,columnBox,{width:innerWidth,height:innerHeight},overlay.scrollHeight+2,limits);
    overlay.style.left=next.left+'px';
    overlay.style.top=next.top+'px';
    overlay.style.visibility='visible';
    active=button;
  }
  document.addEventListener('pointerover',event=>{
    const button=event.target.closest?.(triggerSelector);
    if(button && !button.contains(event.relatedTarget))show(button);
  });
  document.addEventListener('pointerout',event=>{
    if(active && event.target.closest?.(triggerSelector)===active &&
       !active.contains(event.relatedTarget))hide();
  });
  document.addEventListener('focusin',event=>{
    const button=event.target.closest?.(triggerSelector);
    // Mouse clicks can focus a button but must never pin the explanation open.
    if(button?.matches(':focus-visible'))show(button);
  });
  document.addEventListener('focusout',event=>{
    if(active && event.target.closest?.(triggerSelector)===active)hide();
  });
  document.addEventListener('keydown',event=>{
    if(!active)return;
    if(event.key==='Escape'){hide();return;}
    if(document.activeElement!==active)return;
    const movements={ArrowDown:44,ArrowUp:-44,PageDown:250,PageUp:-250};
    if(event.key in movements){overlay.scrollTop+=movements[event.key];event.preventDefault();}
    else if(event.key==='Home'){overlay.scrollTop=0;event.preventDefault();}
    else if(event.key==='End'){overlay.scrollTop=overlay.scrollHeight;event.preventDefault();}
  });
  document.addEventListener('wheel',event=>{
    if(active && event.target.closest?.(triggerSelector)===active) {
      overlay.scrollTop+=event.deltaY;event.preventDefault();
    }
  },{passive:false});
  document.addEventListener('scroll',event=>{if(event.target!==overlay)hide();},true);
  document.addEventListener('pointerdown',event=>{if(!event.target.closest?.(triggerSelector))hide();});
  addEventListener('resize',hide);
})(typeof window!=='undefined'?window:globalThis);
