/* External tips of each feature, independent of its multipart segmentation. */
(function(root){
  'use strict';
  const cache=new WeakMap();
  const key=point=>`${point[0]},${point[1]}`; // XY only; never join across features or nearby gaps.
  function geometryParts(geometry){
    if(cache.has(geometry))return cache.get(geometry);
    const paths=geometry.type==='LineString'?[geometry.coordinates]:geometry.coordinates;
    const ends=new Map(),parts=[];
    // GDB joins may differ by fractions of a millimetre. Match identities only;
    // preserve every coordinate and never bridge a real route gap.
    const origin=paths.find(p=>p?.length)?.[0]||[0,0];
    const scaleX=111320*Math.cos(origin[1]*Math.PI/180),scaleY=111320,tolerance=.001;
    const cells=new Map(),nodes=[];
    function node(point,create=false){
      const x=(point[0]-origin[0])*scaleX,y=(point[1]-origin[1])*scaleY;
      const col=Math.floor(x/tolerance),row=Math.floor(y/tolerance);
      for(let dx=-1;dx<=1;dx++)for(let dy=-1;dy<=1;dy++){
        for(const index of cells.get(`${col+dx},${row+dy}`)||[]){
          const known=nodes[index];
          if(Math.hypot(x-known.x,y-known.y)<=tolerance)return index;
        }
      }
      if(!create)return null;
      const index=nodes.length;nodes.push({x,y});
      const cell=`${col},${row}`;if(!cells.has(cell))cells.set(cell,[]);cells.get(cell).push(index);
      return index;
    }
    for(const path of paths){
      if(!path?.length)continue;
      let start=0,end=path.length-1;
      // Repeated coordinates at a tip do not turn it into an internal junction.
      while(start<end&&key(path[start])===key(path[start+1]))start++;
      while(end>start&&key(path[end])===key(path[end-1]))end--;
      const tips=start<end?[path[start],path[end]]:[];
      for(const point of tips){const id=node(point,true);ends.set(id,(ends.get(id)||0)+1);}
      parts.push({path,start,end,tips});
    }
    // A part ending at an interior vertex is also a junction (e.g. a branch).
    for(const {path,start,end} of parts){
      let previous=key(path[start]);
      for(let i=start+1;i<end;i++){
        const id=key(path[i]);
        const index=node(path[i]);
        if(id!==previous&&index!==null)ends.set(index,ends.get(index)+2);
        previous=id;
      }
    }
    const result=parts.map(({path,tips})=>({path,endpoints:tips.filter(p=>ends.get(node(p))===1)}));
    cache.set(geometry,result);
    return result;
  }
  function paths(features){
    return features.flatMap(feature=>geometryParts(feature.geometry).map(part=>({...part,feature})));
  }
  if(typeof module==='object'&&module.exports)module.exports={paths,geometryParts};
  else root.rotaRouteEndpoints={paths,geometryParts};
})(typeof window==='undefined'?globalThis:window);
