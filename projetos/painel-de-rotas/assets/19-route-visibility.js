/* One selection/hover rule for all four map pages. */
(function(root){
  'use strict';
  function field(payload){return payload.selectionMode==='line'?'linha_id':'uid';}
  function key(payload,feature){return payload.selectionMode==='line'?feature.linha_id:feature.id;}
  function filter(payload,selected){return selected?['==',['get',field(payload)],selected]:null;}
  function features(payload,selected){
    const all=payload.features||[];
    return selected?all.filter(feature=>key(payload,feature)===selected):all;
  }
  function previewFilter(payload,feature){
    const id=feature&&(payload.features||[]).some(current=>current.id===feature.id)?feature.id:'';
    return ['==',['get','uid'],id];
  }
  function endpointFilter(payload,selected,hovered){return filter(payload,selected)||hoverFilter(payload,null,hovered);}
  function hoverFilter(payload,selected,feature){
    return ['==',['get',field(payload)],!selected&&feature?key(payload,feature):''];
  }
  if(typeof module==='object'&&module.exports)module.exports={field,key,filter,features,hoverFilter,endpointFilter,previewFilter};
  else root.rotaRouteVisibility={field,key,filter,features,hoverFilter,endpointFilter,previewFilter};
})(typeof window==='undefined'?globalThis:window);
