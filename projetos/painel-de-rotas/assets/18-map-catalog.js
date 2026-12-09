/* Exact immutable geometry catalogues. Filtering transmits IDs, not coordinates. */
(function(root) {
  'use strict';
  function create(load, maxEntries=4) {
    const catalogs=new Map(), hydrated=new WeakMap();
    function catalog(url) {
      if(catalogs.has(url)) {
        const promise=catalogs.get(url);catalogs.delete(url);catalogs.set(url,promise);return promise;
      }
      const promise=Promise.resolve().then(()=>load(url)).then(payload=>{
        if(!payload || !Array.isArray(payload.features))throw new Error('Catálogo de rotas inválido.');
        const index=new Map(payload.features.map(feature=>[feature.id,feature]));
        if(index.size!==payload.features.length)throw new Error('Identificadores repetidos no catálogo.');
        return {payload,index};
      }).catch(error=>{catalogs.delete(url);throw error;});
      catalogs.set(url,promise);
      while(catalogs.size>maxEntries)catalogs.delete(catalogs.keys().next().value);
      return promise;
    }
    async function hydrate(transport) {
      if(!transport?.catalog)return transport;
      if(hydrated.has(transport))return hydrated.get(transport);
      if(!(transport.featureIds||[]).length) {
        const {catalog:_,featureIds:__,featureCount:___,...metadata}=transport;
        const result=Promise.resolve({...metadata,features:[]});hydrated.set(transport,result);return result;
      }
      const promise=catalog(transport.catalog).then(({payload,index})=>{
        const {catalog:_,featureIds,featureCount:__,...metadata}=transport;
        const features=(featureIds||[]).map(id=>{
          const feature=index.get(id);
          if(!feature)throw new Error('Uma rota do recorte não está no catálogo. Atualize a página.');
          return feature;
        });
        return {...payload,...metadata,features};
      }).catch(error=>{hydrated.delete(transport);throw error;});
      hydrated.set(transport,promise);
      return promise;
    }
    return {hydrate};
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={create};
  else root.rotaMapCatalog=create(async url=>{
    const response=await fetch(url,{cache:'force-cache'});
    if(!response.ok)throw new Error('Não foi possível carregar as rotas. Atualize a página.');
    return response.json();
  });
})(typeof window==='undefined'?globalThis:window);
