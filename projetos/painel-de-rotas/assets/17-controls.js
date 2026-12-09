/* Shift + primary drag rotates the scene; ordinary dragging stays with MapLibre. */
(function(root){
  'use strict';
  function install(map,canPitch=()=>true){
    const canvas=map.getCanvas();let drag=null,ignoreClickUntil=0;
    map.boxZoom.disable();
    const finish=()=>{
      if(!drag)return;
      const previous=drag;drag=null;ignoreClickUntil=Date.now()+250;
      if(canvas.hasPointerCapture?.(previous.id))canvas.releasePointerCapture(previous.id);
      if(previous.pan)map.dragPan.enable();
      canvas.style.cursor='';
    };
    canvas.addEventListener('pointerdown',event=>{
      if(event.button!==0 || !event.shiftKey || event.pointerType==='touch')return;
      event.preventDefault();event.stopImmediatePropagation();map.stop();
      drag={id:event.pointerId,x:event.clientX,y:event.clientY,bearing:map.getBearing(),pitch:map.getPitch(),pan:map.dragPan.isEnabled()};
      map.dragPan.disable();canvas.setPointerCapture?.(event.pointerId);canvas.style.cursor='grabbing';
    },true);
    canvas.addEventListener('pointermove',event=>{
      if(!drag || event.pointerId!==drag.id)return;
      if(!event.shiftKey || !(event.buttons&1)){finish();return;}
      event.preventDefault();event.stopImmediatePropagation();
      map.jumpTo({bearing:drag.bearing+(event.clientX-drag.x)*.6,
        pitch:canPitch()?Math.max(0,Math.min(map.getMaxPitch(),drag.pitch-(event.clientY-drag.y)*.45)):0});
    },true);
    canvas.addEventListener('pointerup',finish,true);
    canvas.addEventListener('pointercancel',finish,true);
    canvas.addEventListener('lostpointercapture',finish);
    canvas.addEventListener('click',event=>{
      if(Date.now()<ignoreClickUntil){event.preventDefault();event.stopImmediatePropagation();}
    },true);
    const keyup=event=>{if(event.key==='Shift')finish();};
    window.addEventListener('keyup',keyup);window.addEventListener('blur',finish);
    map.on('remove',()=>{finish();window.removeEventListener('keyup',keyup);window.removeEventListener('blur',finish);});
    return {active:()=>!!drag};
  }
  // Soften only edges with content outside the scroll viewport. No overlay may
  // intercept a click or wheel event, and short/hidden panels stay fully clear.
  function installPanelEdges(scene){
    if(!scene)return()=>{};
    const entries=['left','right'].map(side=>({
      panel:scene.querySelector('.scene-'+side),
      effects:scene.querySelector('.panel-scroll-effects--'+side)
    })).filter(entry=>entry.panel&&entry.effects);
    let frame=0;
    const flag=(element,key,value)=>{
      const next=String(value);
      if(element.dataset[key]!==next)element.dataset[key]=next;
    };
    const update=()=>{
      frame=0;
      for(const {panel,effects} of entries){
        const overflow=panel.clientHeight>0&&panel.scrollHeight-panel.clientHeight>2;
        const above=overflow&&panel.scrollTop>2;
        const below=overflow&&panel.scrollHeight-panel.clientHeight-panel.scrollTop>2;
        for(const element of [panel,effects]){
          flag(element,'scrollStartHidden',above);
          flag(element,'scrollEndHidden',below);
        }
      }
    };
    const schedule=()=>{if(!frame)frame=requestAnimationFrame(update);};
    const resize=new ResizeObserver(schedule);
    const changes=new MutationObserver(schedule);
    for(const {panel} of entries){
      panel.addEventListener('scroll',schedule,{passive:true});
      resize.observe(panel);
      [...panel.children].forEach(child=>resize.observe(child));
      changes.observe(panel,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['class','style','hidden']});
    }
    changes.observe(scene,{attributes:true,attributeFilter:['class']});
    update();
    return()=>{
      resize.disconnect();changes.disconnect();cancelAnimationFrame(frame);
      for(const {panel,effects} of entries){
        panel.removeEventListener('scroll',schedule);
        for(const element of [panel,effects]){
          delete element.dataset.scrollStartHidden;delete element.dataset.scrollEndHidden;
        }
      }
    };
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={install,installPanelEdges};
  else root.rotaControls={install,installPanelEdges};
})(typeof window!=='undefined'?window:globalThis);
