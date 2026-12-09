/* Presentation-only DEM for the example region and its first municipal neighbour ring.
   Source: Mapterhorn; territorial mesh: synthetic.
   Original route data is never passed through this transform. */
(function(root) {
  'use strict';
  const BASE_METERS = 5000; // A presentation plinth, not geographic elevation.
  const decode = (r,g,b) => r*256+g+b/256-32768;
  const encode = height => {
    const value = Math.max(0,Math.min(16777215,Math.round((height+32768)*256)));
    return [(value>>16)&255,(value>>8)&255,value&255];
  };
  function pixel(lon, lat, z, x, y, size) {
    const n = Math.pow(2,z), r = lat*Math.PI/180;
    return [((lon+180)/360*n-x)*size,((1-Math.asinh(Math.tan(r))/Math.PI)/2*n-y)*size];
  }
  const smooth = t => { const v=Math.max(0,Math.min(1,t)); return v*v*(3-2*v); };
  // A presentation apron in the ocean, not bathymetry or a change to the state boundary.
  function coastAt(polygons,lat) {
    if(lat<=0 || lat>=3)return null;
    const hits=[];
    for(const polygon of polygons)for(let i=1;i<polygon[0].length;i++){
      const a=polygon[0][i-1],b=polygon[0][i];
      if((a[1]>lat)!==(b[1]>lat))hits.push(a[0]+(lat-a[1])*(b[0]-a[0])/(b[1]-a[1]));
    }
    return hits.length?Math.max(...hits):null;
  }
  function apron(lon,lat,coast,inner=coast) {
    if(coast===null || lon<inner-.035)return 0;
    const taper=Math.min(smooth(lat/.16),smooth((3-lat)/.16));
    const shelf=.24*taper, slope=.56*taper;
    // Keep roughly 24 km of ocean level with the model before a broad descent.
    // The small inland overlap closes the antialiasing seam at the shoreline.
    return slope>0?smooth(1-Math.max(0,lon-coast-shelf)/slope):0;
  }
  function profileAt(profile,lat){
    if(lat<=profile[0][0] || lat>=profile[profile.length-1][0])return null;
    let lo=0,hi=profile.length-1;
    while(hi-lo>1){const mid=(lo+hi)>>1;if(profile[mid][0]<lat)lo=mid;else hi=mid;}
    const a=profile[lo],b=profile[hi],t=(lat-a[0])/(b[0]-a[0]);
    return [a[1]+t*(b[1]-a[1]),a[2]+t*(b[2]-a[2])];
  }
  function createTileCache(load,maxEntries=16){
    const cache=new Map();
    return key=>{
      if(cache.has(key)){
        const value=cache.get(key);cache.delete(key);cache.set(key,value);return value;
      }
      const promise=Promise.resolve().then(()=>load(key)).catch(error=>{cache.delete(key);throw error;});
      cache.set(key,promise);
      while(cache.size>maxEntries)cache.delete(cache.keys().next().value);
      return promise;
    };
  }
  function register(boundary,profile) {
    const polygons = boundary.features.flatMap(f=>f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.coordinates);
    const compiled=new Map();
    // Relief and hillshade need identical source pixels. Share both download
    // and WebP decode, bounded to 16 source tiles (~16 MiB). A cancelled consumer
    // must not abort the other protocol's copy of the same tile.
    const sourcePixels=createTileCache(async key=>{
      const response=await fetch(`https://tiles.mapterhorn.com/${key}.webp`);
      if(!response.ok)throw new Error('Não foi possível obter a elevação real.');
      const bitmap=await createImageBitmap(await response.blob(),{colorSpaceConversion:'none',premultiplyAlpha:'none'});
      const canvas=document.createElement('canvas');canvas.width=canvas.height=512;
      const context=canvas.getContext('2d',{willReadFrequently:true});
      context.drawImage(bitmap,0,0,512,512);bitmap.close();
      return context.getImageData(0,0,512,512).data;
    });
    function contours(z,size){
      if(compiled.has(z))return compiled.get(z);
      const result=polygons.map(polygon=>{
        const path=new Path2D();let xmin=Infinity,ymin=Infinity,xmax=-Infinity,ymax=-Infinity;
        for(const ring of polygon){
          let previous=null;
          ring.forEach(([lon,lat],i)=>{
            const p=pixel(lon,lat,z,0,0,size);
            xmin=Math.min(xmin,p[0]);xmax=Math.max(xmax,p[0]);ymin=Math.min(ymin,p[1]);ymax=Math.max(ymax,p[1]);
            if(!i){path.moveTo(...p);previous=p;}
            else if(Math.hypot(p[0]-previous[0],p[1]-previous[1])>.2){path.lineTo(...p);previous=p;}
          });
          path.closePath();
        }
        return {path,xmin,ymin,xmax,ymax};
      });
      compiled.set(z,result);if(compiled.size>4)compiled.delete(compiled.keys().next().value);
      return result;
    }
    const protocol = async (request, controller) => {
      const match = request.url.match(/^demo-(relief|shade):\/\/(\d+)\/(\d+)\/(\d+)$/);
      if (!match) throw new Error('Endereço de relevo inválido.');
      const shade=match[1]==='shade', [z,x,y] = match.slice(2).map(Number), size = 512;
      const padding = 16;
      const mask = document.createElement('canvas'); mask.width=mask.height=size+padding*2;
      const mc=mask.getContext('2d',{willReadFrequently:true});
      mc.fillStyle='#fff'; mc.filter='blur(2px)';
      mc.translate(padding-x*size,padding-y*size);
      for(const c of contours(z,size)){
        if(c.xmax<x*size-padding || c.xmin>(x+1)*size+padding || c.ymax<y*size-padding || c.ymin>(y+1)*size+padding)continue;
        mc.fill(c.path,'evenodd');
      }
      const coverage=mc.getImageData(padding,padding,size,size).data;
      const hasState=coverage.some((v,i)=>i%4===3 && v>0);
      const canvas=document.createElement('canvas');canvas.width=canvas.height=size;
      const context=canvas.getContext('2d',{willReadFrequently:true});
      const image=context.getImageData(0,0,size,size), data=image.data;
      if(hasState)data.set(await sourcePixels(`${z}/${x}/${y}`));
      if(controller.signal.aborted)throw new DOMException('Carregamento cancelado.','AbortError');
      const n=2**z;
      for(let row=0;row<size;row++){
        const lat=Math.atan(Math.sinh(Math.PI*(1-2*(y+(row+.5)/size)/n)))*180/Math.PI;
        const coast=shade?null:profileAt(profile,lat);
        for(let col=0;col<size;col++){
          const i=(row*size+col)*4, alpha=coverage[i+3]/255;
          const lon=(x+(col+.5)/size)/n*360-180;
          const real=alpha*Math.max(0,decode(data[i],data[i+1],data[i+2]));
          const height=real+(shade?0:BASE_METERS*Math.max(alpha,apron(lon,lat,coast?.[1]??null,coast?.[0]??null)));
          const value=encode(height);data[i]=value[0];data[i+1]=value[1];data[i+2]=value[2];data[i+3]=255;
        }
      }
      context.putImageData(image,0,0);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!blob)throw new Error('Falha ao preparar o relevo para visualização.');
      return {data:await blob.arrayBuffer()};
    };
    maplibregl.addProtocol('demo-relief',protocol);
    maplibregl.addProtocol('demo-shade',protocol);
  }
  const api={decode,encode,pixel,coastAt,apron,profileAt,register,createTileCache,BASE_METERS};
  if(typeof module!=='undefined' && module.exports)module.exports=api;
  else root.rotaTerrain=api;
})(typeof window!=='undefined'?window:globalThis);
