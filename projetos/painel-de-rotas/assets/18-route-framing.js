/* Fit the rendered terrain-draped route, not just its flat geographic bounds. */
(function(root){
  'use strict';
  function screenBounds(points,project){
    let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
    for(const coordinate of points){
      const p=project(coordinate);
      if(!p||!Number.isFinite(p.x)||!Number.isFinite(p.y))return null;
      left=Math.min(left,p.x);right=Math.max(right,p.x);
      top=Math.min(top,p.y);bottom=Math.max(bottom,p.y);
    }
    return Number.isFinite(left)?{left,right,top,bottom}:null;
  }
  function correction(box,view){
    if(!box)return null;
    const ratio=Math.max((box.right-box.left)/(view.right-view.left),(box.bottom-box.top)/(view.bottom-view.top));
    const center=[(box.left+box.right)/2,(box.top+box.bottom)/2];
    const target=[(view.left+view.right)/2,(view.top+view.bottom)/2];
    const outside=box.left<view.left||box.right>view.right||box.top<view.top||box.bottom>view.bottom;
    if(!outside&&Math.hypot(center[0]-target[0],center[1]-target[1])<8)return null;
    return {center,target,zoomOut:ratio>1?Math.log2(ratio)+.10:0};
  }
  function create(map,getPadding){
    let job=null,frame=0;
    const canvas=map.getCanvas();
    function cancel(){job=null;cancelAnimationFrame(frame);frame=0;}
    function viewport(){
      const container=map.getContainer(),bounds=container.getBoundingClientRect();
      const pad=getPadding()||{top:85,bottom:100,left:45,right:45};
      const width=container.clientWidth,height=container.clientHeight;
      const margin=Math.min(32,width*.035,height*.045);
      const view={left:pad.left+margin,right:width-pad.right-margin,top:pad.top+margin,bottom:height-pad.bottom-margin};
      const controls=container.querySelector('.maplibregl-ctrl-top-right');
      const controlBounds=controls?.getBoundingClientRect();
      if(width>980&&controlBounds?.width&&controlBounds.bottom-bounds.top>view.top){
        view.right=Math.min(view.right,controlBounds.left-bounds.left-16);
      }
      // Retain a usable rectangle in small/resizing viewports.
      if(view.right-view.left<100){view.left=pad.left;view.right=width-pad.right;}
      if(view.bottom-view.top<100){view.top=pad.top;view.bottom=height-pad.bottom;}
      return {view,width,height};
    }
    function schedule(){if(job&&!frame)frame=requestAnimationFrame(settle);}
    const targetElevation=center=>{
      const value=map.queryTerrainElevation?.(center);
      return Number.isFinite(value)&&value>0?value:0;
    };
    function approach(){
      if(!job)return;
      const elevation=targetElevation(job.camera.center);
      job.phase='fit';
      // easeTo does not accept elevation. Seed the public center elevation first
      // so a sea-level camera cannot dive into the raised state during the flight.
      if(elevation>0)map.setCenterElevation(elevation);
      const options={...job.camera,zoom:job.camera.zoom-(map.getPitch()>0?.25:0),padding:0,duration:job.duration};
      if(job.cold&&elevation===0){
        // No DEM at the target even after idle: stay above a possible late plinth.
        options.zoom=Math.min(options.zoom,job.warmZoom);
        map.jumpTo({...options,elevation:0});
      }else map.easeTo(options);
      schedule();
    }
    function settle(){
      frame=0;
      if(!job||map.isMoving())return;
      if(job.phase==='warm'){
        if(job.idleReady||targetElevation(job.camera.center)>0)approach();
        return;
      }
      const {view}=viewport();
      if(view.right<=view.left||view.bottom<=view.top)return;
      // Map.project includes the loaded DEM and its exaggeration.
      const box=screenBounds(job.points,p=>map.project(p));
      const adjust=correction(box,view);
      if(!adjust||job.rounds>=12)return;
      job.rounds++;
      if(adjust.zoomOut>0){
        map.zoomTo(Math.max(map.getMinZoom(),map.getZoom()-adjust.zoomOut),{duration:0});
      }else{
        map.panBy([adjust.center[0]-adjust.target[0],adjust.center[1]-adjust.target[1]],{duration:0});
      }
      schedule();
    }
    function fit(points,bounds,duration){
      cancel();map.stop();
      if(!points.length)return;
      const {view,width,height}=viewport();
      const padding={left:view.left,right:width-view.right,top:view.top,bottom:height-view.bottom};
      const camera=map.cameraForBounds(bounds,{padding,bearing:map.getBearing(),maxZoom:12});
      if(!camera)return;
      const terrain=map.getTerrain?.();
      const warmZoom=8.5-Math.log2(Math.max(1,Number(terrain?.exaggeration)||1));
      const cold=map.getPitch()>0&&terrain&&targetElevation(camera.center)===0&&camera.zoom>warmZoom;
      job={points,rounds:0,camera,duration,warmZoom,cold,phase:cold?'warm':'fit',idleReady:false};
      if(cold){
        // Wait at a safe altitude for the target's DEM, without turning terrain off.
        map.jumpTo({center:camera.center,bearing:map.getBearing(),zoom:warmZoom,elevation:0,padding:0});
        schedule();
      }else approach();
    }
    // Recheck after the camera stops and after terrain tiles finish loading.
    // User gestures cancel the job, so a later tile cannot pull the map back.
    const onUserMove=event=>{if(event.originalEvent)cancel();};
    const onIdle=()=>{if(job?.phase==='warm')job.idleReady=true;schedule();};
    map.on('movestart',onUserMove);map.on('moveend',schedule);map.on('idle',onIdle);
    canvas.addEventListener('pointerdown',cancel,{passive:true});
    canvas.addEventListener('wheel',cancel,{passive:true});
    canvas.addEventListener('keydown',cancel);
    map.on('remove',()=>{
      cancel();map.off('movestart',onUserMove);map.off('moveend',schedule);map.off('idle',onIdle);
      canvas.removeEventListener('pointerdown',cancel);canvas.removeEventListener('wheel',cancel);canvas.removeEventListener('keydown',cancel);
    });
    return {fit,cancel};
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={screenBounds,correction,create};
  else root.rotaRouteFraming={create};
})(typeof window!=='undefined'?window:globalThis);
