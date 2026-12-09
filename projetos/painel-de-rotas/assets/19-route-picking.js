/* Pick the visible stroke, using the same source order as the renderer. */
(function(root){
  function pick(point, paths, layers, selected, selectionMode){
    const distance=(a,b)=>{
      const dx=b.x-a.x,dy=b.y-a.y,den=dx*dx+dy*dy;
      const t=den?Math.max(0,Math.min(1,((point.x-a.x)*dx+(point.y-a.y)*dy)/den)):0;
      return (point.x-a.x-t*dx)**2+(point.y-a.y-t*dy)**2;
    };
    let closest=null,best=64,selectedTop=false;
    for(const item of paths){
      const points=item.points;let d=Infinity;
      if(layers.includes('routes'))for(let i=1;i<points.length;i++)d=Math.min(d,distance(points[i-1],points[i]));
      if(layers.includes('endpoints')){
        const endpoints=item.endpoints??(points.length?[points[0],points.at(-1)]:[]);
        for(const endpoint of endpoints)d=Math.min(d,distance(endpoint,endpoint));
      }
      const isSelected=layers.includes('routes') && (selectionMode==='line'?item.feature.linha_id:item.feature.id)===selected;
      const tied=Math.abs(d-best)<.01;
      if(d<64 && ((d<best&&!tied) || (tied&&(!selectedTop||isSelected)))){
        best=d;closest=item.feature;selectedTop=isSelected;
      }
    }
    return closest;
  }
  function candidates(point, paths, layers, selected, selectionMode){
    const byId=new Map();
    const distance=(a,b)=>{
      const dx=b.x-a.x,dy=b.y-a.y,den=dx*dx+dy*dy;
      const t=den?Math.max(0,Math.min(1,((point.x-a.x)*dx+(point.y-a.y)*dy)/den)):0;
      return (point.x-a.x-t*dx)**2+(point.y-a.y-t*dy)**2;
    };
    paths.forEach((item,order)=>{
      let d=Infinity;
      if(layers.includes('routes'))for(let i=1;i<item.points.length;i++)d=Math.min(d,distance(item.points[i-1],item.points[i]));
      if(layers.includes('endpoints')){
        const endpoints=item.endpoints??(item.points.length?[item.points[0],item.points.at(-1)]:[]);
        for(const endpoint of endpoints)d=Math.min(d,distance(endpoint,endpoint));
      }
      if(d>=64)return;
      const id=item.feature.id,previous=byId.get(id);
      byId.set(id,{feature:item.feature,distance:Math.min(d,previous?.distance??Infinity),order,
        selected:(selectionMode==='line'?item.feature.linha_id:id)===selected});
    });
    return [...byId.values()].sort((a,b)=>{
      if(Math.abs(a.distance-b.distance)>=.01)return a.distance-b.distance;
      if(a.selected!==b.selected)return Number(b.selected)-Number(a.selected);
      return b.order-a.order;
    }).map(item=>item.feature);
  }
  if(typeof module==='object'&&module.exports)module.exports={pick,candidates};
  else root.rotaRoutePicking={pick,candidates};
})(typeof window==='undefined'?globalThis:window);
