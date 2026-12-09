/* MapLibre terrain and native draped lines: no independent route elevation. */
(function(){
  'use strict';
  const state={map:null,ready:null,latest:null,payload:null,selected:null,fit:null,tilt:null,scale:null,basemap:null,theme:null,terrainFailed:false,renderGeneration:0};
  const motion=()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches?0:650;
  const set=(id,props)=>window.dash_clientside.set_props(id,props);
  const status=text=>set('map-status',{children:text,style:{display:text?'block':'none'}});
  function scenePadding(){
    const scene=document.querySelector('.map-scene');
    if(!scene)return null;
    // The central workstation contains the map in its own unobscured pane.
    if(scene.classList.contains('central-layout'))return {top:60,bottom:86,left:52,right:52};
    const map=state.map.getContainer(),height=map.clientHeight,width=map.clientWidth;
    const dock=document.querySelector('.scene-dock');
    const bottom=dock?height-dock.getBoundingClientRect().top+18:135;
    const rail=scene.classList.contains('sidenav-layout')?document.querySelector('.central-rail'):null;
    const railInset=rail?rail.getBoundingClientRect().right+12:0;
    const toolbar=rail?document.querySelector('.scene-toolbar'):null;
    const top=toolbar?toolbar.getBoundingClientRect().bottom+18:rail?48:165;
    if(width<=980)return {top:Math.min(rail?top:290,height*.36),bottom:Math.min(bottom,height*.32),left:railInset||28,right:28};
    const hidden=scene.classList.contains('is-expanded');
    const left=document.querySelector('.scene-left'),right=document.querySelector('.scene-right');
    const leftBounds=left?.getBoundingClientRect(),rightBounds=right?.getBoundingClientRect();
    return {top:Math.min(top,height*.25),bottom:Math.min(bottom,height*.3),
      left:hidden||!leftBounds?.width?Math.max(45,railInset):leftBounds.right+28,
      right:hidden||!rightBounds?.width?45:width-rightBounds.left+28};
  }
  function paths(features){return rotaRouteEndpoints.paths(features);}
  function hover(feature){
    const {payload,selected}=state.latest;
    const filter=rotaRouteVisibility.hoverFilter(payload,selected,feature);
    const token=JSON.stringify(filter);
    if(token===state.hoverToken)return;
    state.hoverToken=token;
    for(const layer of ['route-hover','route-hover-color'])state.map.setFilter(layer,filter);
    state.map.setFilter('route-endpoints',rotaRouteVisibility.endpointFilter(payload,selected,feature));
  }
  function preview(feature){
    const filter=rotaRouteVisibility.previewFilter(state.latest.payload,feature);
    const token=JSON.stringify(filter);
    if(token===state.previewToken)return;
    state.previewToken=token;
    for(const layer of ['route-preview','route-preview-color','route-preview-endpoints']){
      if(state.map.getLayer(layer))state.map.setFilter(layer,filter);
    }
  }
  function fit(features,duration=motion()){
    const segments=paths(features);if(!segments.length)return;
    const points=segments.flatMap(d=>d.path.map(p=>p.slice(0,2)));
    const bounds=new maplibregl.LngLatBounds();points.forEach(p=>bounds.extend(p));
    state.framer.fit(points,bounds,duration);
  }
  function fitState(duration=motion()){
    state.framer?.cancel();
    const padding=scenePadding();
    const camera=state.map.cameraForBounds([[0,0],[4,3]],{padding:padding||{top:60,bottom:70,left:30,right:30}});
    if(!camera)return;
    const workstation=document.querySelector('.central-layout');
    const extraZoom=state.map.getPitch()>0 ? (workstation ? (state.map.getContainer().clientWidth>640 ? 0.55 : 0) : (!padding ? 0.45 : 0)) : 0;
    state.map.easeTo({...camera,zoom:camera.zoom+extraZoom,duration});
  }
  function changeView(is3d,elevation){
    const map=state.map;
    state.framer?.cancel();
    if(state.finishView)map.off('moveend',state.finishView);
    state.finishView=null;
    map.stop();
    // Do not animate an old sea-level camera while newly loaded terrain is
    // lifting its center. At city zoom that can place the camera underground.
    map.setTerrain(null);
    const finish=()=>{
      map.off('moveend',finish);state.finishView=null;
      if(is3d&&!state.terrainFailed)map.setTerrain({source:'terrain-demo',exaggeration:Number(elevation||1)});
      map.triggerRepaint();
    };
    state.finishView=finish;
    map.once('moveend',finish);
    map.easeTo({pitch:is3d?56:0,bearing:is3d?-16:0,duration:motion()});
  }
  async function init(){
    if(state.ready)return state.ready;
    state.ready=(async()=>{
      const [boundary,profile,footprint,stateBoundary]=await Promise.all(['/assets/demo-regional-relief.geojson','/assets/demo-coast-profile.json','/assets/demo-regional-footprint.geojson','/assets/demo-boundary-display.geojson'].map(async url=>{
        const response=await fetch(url);if(!response.ok)throw new Error('Contorno de região ilustrativa indisponível.');return response.json();
      }));
      rotaTerrain.register(boundary,profile);
      const map=state.map=new maplibregl.Map({container:'map',center:[2,1.5],zoom:6.7,pitch:56,bearing:-16,maxPitch:75,
        canvasContextAttributes:{antialias:true},style:'/assets/map-style.json',attributionControl:document.querySelector('.map-scene')?{compact:true}:true});
      // MapLibre 5.8.0 only releases its terrain elevation hold when an animated
      // move uses freezeElevation. Include native zoom/compass controls, which
      // also call these public methods, so late DEM tiles can lift the camera.
      for(const method of ['easeTo','flyTo']){
        const animate=map[method];
        map[method]=function(options,eventData){return animate.call(this,{...options,freezeElevation:true},eventData);};
      }
      state.framer=rotaRouteFraming.create(map,scenePadding);
      const controls=rotaControls.install(map,()=>((state.latest?.tiltCount||0)%2===0));
      map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'top-right');
      map.addControl(new maplibregl.ScaleControl({unit:'metric'}),'bottom-left');
      // Align the scale and credits to the dock's edges, including after resizing.
      const scene=document.querySelector('.map-scene.restored-layout');
      const releasePanelEdges=rotaControls.installPanelEdges(scene);
      map.on('remove',releasePanelEdges);
      const dock=scene?.querySelector('.scene-dock');
      if(dock){
        const footerMeta=[...map.getContainer().querySelectorAll('.maplibregl-ctrl-bottom-left,.maplibregl-ctrl-bottom-right')];
        const credits=map.getContainer().querySelector('.maplibregl-ctrl-attrib');
        const creditText=credits?.querySelector('.maplibregl-ctrl-attrib-inner');
        const updateDockBounds=()=>{
          const bar=dock.getBoundingClientRect(),bounds=map.getContainer().getBoundingClientRect();
          // Reserve a single credits row on every tab, independent of the legend
          // length. Measure text itself so the dock cannot grow in a resize loop.
          let minimumWidth=0;
          if(creditText){
            const range=document.createRange();range.selectNodeContents(creditText);
            const style=getComputedStyle(credits);
            minimumWidth=Math.ceil(range.getBoundingClientRect().width+parseFloat(style.paddingLeft)+parseFloat(style.paddingRight)+120);
          }
          const values={height:Math.ceil(bar.height),left:bar.left-bounds.left,right:bounds.right-bar.right,width:bar.width,
            'min-width':minimumWidth,
            'meta-height':Math.max(0,...footerMeta.map(element=>element.getBoundingClientRect().height))};
          for(const [key,value] of Object.entries(values)){
            const property=`--bottom-dock-${key}`,pixels=`${Math.max(0,value)}px`;
            if(scene.style.getPropertyValue(property)!==pixels)scene.style.setProperty(property,pixels);
          }
        };
        const dockObserver=new ResizeObserver(updateDockBounds);
        const creditObserver=new MutationObserver(updateDockBounds);
        if(creditText)creditObserver.observe(creditText,{childList:true,subtree:true,characterData:true});
        dockObserver.observe(dock);dockObserver.observe(map.getContainer());
        footerMeta.forEach(element=>dockObserver.observe(element));updateDockBounds();
        map.on('remove',()=>{
          dockObserver.disconnect();creditObserver.disconnect();
          for(const key of ['height','left','right','width','min-width','meta-height'])scene.style.removeProperty(`--bottom-dock-${key}`);
        });
      }
      if(document.querySelector('.central-layout'))map.once('load',()=>{
        // Créditos permanecem acessíveis pelo botão de informação do mapa.
        const credits=map.getContainer().querySelector('.maplibregl-ctrl-attrib.maplibregl-compact-show');
        if(credits?.open)credits.querySelector('summary')?.click();
      });
      new ResizeObserver(()=>{
        map.resize();
        // Opening the line summary changes the available width after callbacks.
        // Reframe against the final container so a selected route is not cropped.
        if(state.latest?.selected){
          fit(state.latest.payload.features.filter(f=>(state.latest.payload.selectionMode==='line'?f.linha_id:f.id)===state.latest.selected),0);
        }else if(state.payload&&document.querySelector('.map-scene')){
          fitState(0);
        }
      }).observe(document.getElementById('map'));
      map.on('error',event=>{
        if(event.sourceId==='terrain-demo' || event.sourceId==='terrain-shade'){
          state.terrainFailed=true;map.setTerrain(null);
          status('Relevo indisponível. Exibindo rotas em superfície plana; verifique a conexão.');
        } else if(event.sourceId==='satellite')status('Imagem de satélite indisponível. Troque para Mapa ou verifique a conexão.');
        else if(event.sourceId==='openmaptiles')status('Mapa-base indisponível. As rotas continuam acessíveis.');
      });
      map.getCanvas().addEventListener('webglcontextlost',()=>status('A renderização foi interrompida. Atualize a página; os dados continuam na tabela.'));
      await new Promise(resolve=>map.once('style.load',resolve));
      state.baseLayers=map.getStyle().layers.filter(l=>l.type!=='background').map(l=>({id:l.id,visibility:l.layout?.visibility||'visible',isLabel:l.type==='symbol',hasText:!!l.layout?.['text-field']}));
      state.baseLayers.filter(layer=>layer.isLabel).forEach(layer=>map.moveLayer(layer.id));
      map.setPaintProperty('background','background-color','#10212c');
      const demoAttribution='Geometria fictícia';
      const firstSymbol=map.getStyle().layers.find(l=>l.type==='symbol')?.id;
      map.addSource('demo-display',{type:'geojson',data:footprint,attribution:demoAttribution});
      map.addLayer({id:'demo-surface',type:'fill',source:'demo-display',paint:{'fill-color':'#d3e6d2','fill-opacity':.12}},firstSymbol);
      map.addSource('terrain-demo',{type:'raster-dem',tiles:['demo-relief://{z}/{x}/{y}'],tileSize:512,maxzoom:12,encoding:'terrarium',
        attribution:'Relevo: <a href="https://mapterhorn.com/attribution/">© Mapterhorn</a>'});
      map.addSource('terrain-shade',{type:'raster-dem',tiles:['demo-shade://{z}/{x}/{y}'],tileSize:512,maxzoom:12,encoding:'terrarium'});
      map.addLayer({id:'demo-hillshade',type:'hillshade',source:'terrain-shade',paint:{'hillshade-exaggeration':.75,
        'hillshade-shadow-color':'#071924','hillshade-highlight-color':'#b0c2b8','hillshade-accent-color':'#213b48',
        'hillshade-illumination-direction':315}},firstSymbol);
      map.addSource('satellite',{type:'raster',tileSize:256,maxzoom:19,
        tiles:['https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
        attribution:'<a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri World Imagery</a> — Esri, Vantor, Earthstar Geographics, GIS User Community'});
      map.addLayer({id:'satellite',type:'raster',source:'satellite',layout:{visibility:'none'},
        paint:{'raster-opacity':1,'raster-saturation':-.05,'raster-brightness-max':1}},'demo-surface');
      // Dim the context, while preserving the state imagery and coastline.
      map.addSource('outside-demo',{type:'geojson',data:'/assets/demo-regional-context-mask.geojson'});
      map.addLayer({id:'context-dim',type:'fill',source:'outside-demo',paint:{'fill-color':'#05111f','fill-opacity':.18,'fill-antialias':false}},firstSymbol);
      // The state outline is independent of the dissolved regional relief. No
      // wall exists along the internal boundaries inside the raised first neighbour ring.
      map.addSource('state-boundary',{type:'geojson',data:stateBoundary,attribution:demoAttribution});
      map.addLayer({id:'state-boundary-halo',type:'line',source:'state-boundary',
        paint:{'line-color':'#e4eea1','line-width':4,'line-opacity':.18}});
      map.addLayer({id:'state-boundary-line',type:'line',source:'state-boundary',
        paint:{'line-color':'#e4eea1','line-width':2.2,'line-opacity':1}});
      map.addSource('routes',{type:'geojson',data:{type:'FeatureCollection',features:[]},promoteId:'uid'});
      map.addSource('endpoints',{type:'geojson',data:{type:'FeatureCollection',features:[]}});
      map.addLayer({id:'route-glow',type:'line',source:'routes',layout:{'line-cap':'round','line-join':'round'},
        paint:{'line-color':'#06080b','line-width':5.5,'line-opacity':.6,'line-blur':0}});
      map.addLayer({id:'route-lines',type:'line',source:'routes',layout:{'line-cap':'round','line-join':'round'},
        paint:{'line-color':['get','color'],'line-width':2.5,'line-opacity':.95}});
      map.addLayer({id:'route-hover',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#dff7ff','line-width':7,'line-opacity':.9}});
      map.addLayer({id:'route-hover-color',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':['get','color'],'line-width':3.5}});
      map.addLayer({id:'route-selection',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#ffffff','line-width':4.5}});
      // Keep the direction color inside the white selection halo in the KML tab.
      map.addLayer({id:'route-selection-color',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':['get','color'],'line-width':2.5}});
      map.addLayer({id:'route-preview',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#a4e5ff','line-width':9,'line-opacity':.95}});
      map.addLayer({id:'route-preview-color',type:'line',source:'routes',filter:['==',['get','uid'],''],
        layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':['get','color'],'line-width':3.5}});
      map.addLayer({id:'route-preview-endpoints',type:'circle',source:'endpoints',filter:['==',['get','uid'],''],
        paint:{'circle-color':['get','color'],'circle-radius':5,'circle-stroke-color':'#a4e5ff','circle-stroke-width':1.5}});
      map.addLayer({id:'route-endpoints',type:'circle',source:'endpoints',paint:{'circle-color':['get','color'],
        'circle-radius':3.5,'circle-stroke-color':'#ecf6f9','circle-stroke-width':.8}});
      // Native terrain queries can miss a draped line on the raised model. Use
      // the public terrain-aware projector for a consistent screen hit test.
      const pickCaches={visible:null,all:null};
      const invalidatePick=state.invalidatePick=()=>{pickCaches.visible=null;pickCaches.all=null;};
      map.on('move',invalidatePick);
      map.on('sourcedata',invalidatePick);
      const projectedPaths=includeAll=>{
        const cacheKey=includeAll?'all':'visible';
        if(pickCaches[cacheKey])return pickCaches[cacheKey];
        const {payload,selected}=state.latest;
        const visibleFeatures=rotaRouteVisibility.features(payload,selected);
        const visibleIds=new Set(visibleFeatures.map(feature=>feature.id));
        const features=includeAll?payload.features:visibleFeatures;
        pickCaches[cacheKey]=paths(features).map(({path,feature,endpoints})=>{
          const points=[];
          for(let i=0;i<path.length;i++){
            const a=path[Math.max(0,i-1)],b=path[i];
            const steps=i?Math.max(1,Math.ceil(Math.max(Math.abs(b[0]-a[0]),Math.abs(b[1]-a[1]))/.03)):1;
            for(let step=1;step<=steps;step++)points.push(map.project([a[0]+(b[0]-a[0])*step/steps,a[1]+(b[1]-a[1])*step/steps]));
          }
          return {points,feature,endpoints:selected&&visibleIds.has(feature.id)?endpoints.map(p=>map.project(p.slice(0,2))):[]};
        });
        return pickCaches[cacheKey];
      };
      const pick=point=>{
        const closest=rotaRoutePicking.pick(point,projectedPaths(false),state.latest.layers||[],state.latest.selected,state.latest.payload.selectionMode);
        return closest?{properties:{...closest,uid:closest.id}}:null;
      };
      const choose=feature=>{
        if((state.latest.payload.features||[]).some(current=>current.id===feature.id)){
          set('map-click',{data:{id:feature.id,at:Date.now()}});
        }
      };
      const chooser=state.routePicker=rotaRoutePopup.create(map.getContainer(),choose,preview);
      let previousOverlap=null;
      const showChoices=(point,originalEvent)=>{
        originalEvent?.preventDefault();
        const time=originalEvent?.timeStamp??Date.now();
        if(chooser.isOpen()&&previousOverlap&&Math.abs(time-previousOverlap.time)<750&&
           Math.hypot(point.x-previousOverlap.x,point.y-previousOverlap.y)<3)return;
        const features=rotaRoutePicking.candidates(point,projectedPaths(true),state.latest.layers||[],state.latest.selected,state.latest.payload.selectionMode);
        document.getElementById('map-tooltip').style.display='none';hover(null);
        previousOverlap={time,x:point.x,y:point.y};
        chooser.open(point,features,state.latest.payload.colors||{});
      };
      map.on('click',event=>{
        if(event.originalEvent.ctrlKey||event.originalEvent.metaKey){showChoices(event.point,event.originalEvent);return;}
        chooser.close();const feature=pick(event.point);if(feature)choose(feature.properties);
      });
      // macOS may send contextmenu instead of click for Control+click. A DOM
      // listener preserves ordinary right-click and the existing rotation drag.
      const canvas=map.getCanvas();
      let overlapGesture=null;
      const gestureStart=event=>{overlapGesture={x:event.clientX,y:event.clientY,moved:false};};
      const gestureMove=event=>{if(overlapGesture&&event.buttons&&Math.hypot(event.clientX-overlapGesture.x,event.clientY-overlapGesture.y)>4)overlapGesture.moved=true;};
      canvas.addEventListener('pointerdown',gestureStart);canvas.addEventListener('pointermove',gestureMove);
      const contextChoices=event=>{
        if(!event.ctrlKey&&!event.metaKey)return;
        if(overlapGesture?.moved)return;
        event.preventDefault();event.stopPropagation();
        const rect=canvas.getBoundingClientRect();
        showChoices({x:event.clientX-rect.left,y:event.clientY-rect.top},event);
      };
      canvas.addEventListener('contextmenu',contextChoices);
      map.on('movestart',()=>chooser.close());
      map.on('remove',()=>{chooser.destroy();canvas.removeEventListener('contextmenu',contextChoices);canvas.removeEventListener('pointerdown',gestureStart);canvas.removeEventListener('pointermove',gestureMove);});
      map.on('mousemove',event=>{
        if(chooser.isOpen()){document.getElementById('map-tooltip').style.display='none';return;}
        if(controls.active() || event.originalEvent.shiftKey){hover(null);map.getCanvas().style.cursor=controls.active()?'grabbing':'grab';document.getElementById('map-tooltip').style.display='none';return;}
        const feature=pick(event.point),tip=document.getElementById('map-tooltip');
        hover(feature?.properties);
        map.getCanvas().style.cursor=feature?'pointer':'';
        if(!feature){tip.style.display='none';return;}
        const p=feature.properties;tip.textContent=(p.linha_id||'Sem linha_id')+' / '+(p.linha_sentido||'Sem sentido')+'\n'+p.fonte+(p.colorKey?' · '+p.colorKey:'')+' · '+(p.km||'—')+' km';
        tip.style.display='block';tip.style.left=Math.max(8,Math.min(event.point.x+14,map.getContainer().clientWidth-240))+'px';
        tip.style.top=Math.max(8,Math.min(event.point.y+14,map.getContainer().clientHeight-80))+'px';
      });
      map.getCanvas().addEventListener('mouseleave',()=>{hover(null);document.getElementById('map-tooltip').style.display='none';});
      map.on('sourcedata',event=>{
        if(event.sourceId==='terrain-demo' && event.isSourceLoaded && !state.terrainFailed){
          set('terrain-status',{children:'Relevo da região de exemplo · Mapterhorn'});
        }
      });
      fitState(0);
    })();
    return state.ready;
  }
  function draw(){
    const {payload,selected,elevation,layers,fitCount,tiltCount,theme}=state.latest,map=state.map;
    const features=payload.features||[],visible=layers||[],is3d=(tiltCount||0)%2===0;
    state.routePicker?.close();
    if(payload!==state.payload){
      const sourceFeatures=features.map(f=>({type:'Feature',geometry:f.geometry,
        properties:{uid:f.id,linha_id:f.linha_id,linha_sentido:f.linha_sentido,fonte:f.fonte,km:f.km,color:payload.colors[f.colorKey||f.fonte]||'#93bccb'}}));
      map.getSource('routes').setData({type:'FeatureCollection',features:sourceFeatures});
      const endpoints=paths(features).flatMap(d=>d.endpoints.map(p=>({type:'Feature',geometry:{type:'Point',coordinates:p.slice(0,2)},
        properties:{uid:d.feature.id,linha_id:d.feature.linha_id,linha_sentido:d.feature.linha_sentido,fonte:d.feature.fonte,km:d.feature.km,color:payload.colors[d.feature.colorKey||d.feature.fonte]||'#93bccb'}})));
      map.getSource('endpoints').setData({type:'FeatureCollection',features:endpoints});
      state.payload=payload;
      state.invalidatePick();
    }
    if(selected!==state.selected){state.invalidatePick();document.getElementById('map-tooltip').style.display='none';}
    hover(null);
    const selectionField=rotaRouteVisibility.field(payload);
    const selectionFilter=rotaRouteVisibility.filter(payload,selected);
    for(const layer of ['route-glow','route-lines'])map.setFilter(layer,selectionFilter);
    map.setFilter('route-endpoints',rotaRouteVisibility.endpointFilter(payload,selected));
    map.setFilter('route-selection',['==',['get',selectionField],selected||'']);
    map.setFilter('route-selection-color',['==',['get',selectionField],selected||'']);
    map.setPaintProperty('route-selection','line-width',payload.colorBy==='direction'?6.5:4.5);
    map.setLayoutProperty('route-selection-color','visibility',visible.includes('routes')&&payload.colorBy==='direction'?'visible':'none');
    ['route-glow','route-lines','route-selection','route-hover','route-hover-color','route-preview','route-preview-color'].forEach(id=>map.setLayoutProperty(id,'visibility',visible.includes('routes')?'visible':'none'));
    for(const layer of ['route-endpoints','route-preview-endpoints'])map.setLayoutProperty(layer,'visibility',visible.includes('endpoints')?'visible':'none');
    for(const layer of ['state-boundary-halo','state-boundary-line'])map.setLayoutProperty(layer,'visibility',visible.includes('state-boundary')?'visible':'none');
    document.getElementById('state-boundary-legend')?.classList.toggle('is-hidden',!visible.includes('state-boundary'));
    const basemap=visible.includes('basemap');
    if(basemap!==state.basemap || theme!==state.theme){
      const satellite=theme==='satellite';
      state.baseLayers.forEach(layer=>{
        const isLabel=layer.isLabel;
        map.setLayoutProperty(layer.id,'visibility',basemap && (!satellite||isLabel)?layer.visibility:'none');
        if(isLabel && layer.hasText){
          map.setPaintProperty(layer.id,'text-color',satellite?'#d9e4e4':'#a2b9bf');
          map.setPaintProperty(layer.id,'text-halo-color',satellite?'#0d1116':'#141821');
          map.setPaintProperty(layer.id,'text-opacity',satellite?.6:.7);
        }
      });
      map.setLayoutProperty('satellite','visibility',basemap&&satellite?'visible':'none');
      map.setPaintProperty('demo-surface','fill-opacity',satellite?.10:.20);
      map.setPaintProperty('context-dim','fill-opacity',satellite?.42:.18);
      map.setPaintProperty('demo-hillshade','hillshade-exaggeration',satellite?.22:.55);
      state.basemap=basemap;state.theme=theme;
    }
    if(tiltCount!==state.tilt){
      changeView(is3d,elevation);
      set('toggle-3d',{children:is3d?'Vista 2D':'Vista 3D'});
      set('view-label',{children:is3d?'região ilustrativa em relevo':'Vista superior'});
      state.tilt=tiltCount;
    }else if(elevation!==state.scale){
      if(state.finishView)changeView(is3d,elevation);
      else map.setTerrain(is3d&&!state.terrainFailed?{source:'terrain-demo',exaggeration:Number(elevation||1)}:null);
    }
    state.scale=elevation;
    if(fitCount!==state.fit){fitState();state.fit=fitCount;}
    const selectedFeatures=features.filter(f=>(payload.selectionMode==='line'?f.linha_id:f.id)===selected);
    if(payload.focusKey && payload.focusKey!==state.focus && features.length)fit(features);
    state.focus=payload.focusKey||null;
    if(selected&&selected!==state.selected&&selectedFeatures.length)fit(selectedFeatures);
    if(payload.selectionMode==='line'&&selected&&selected!==state.selected&&!document.querySelector('.map-scene')){
      document.getElementById('line-map-layout')?.scrollIntoView({behavior:motion()?'smooth':'instant',block:'start'});
    }
    state.selected=selected;
    if(!state.terrainFailed)status(features.length?'':payload.emptyMessage||'Nenhuma rota exibível neste recorte. Consulte os filtros e a tabela.');
    return {count:features.length,selected:selected||null,ready:true,terrain:is3d&&!state.terrainFailed,theme};
  }
  window.dash_clientside=Object.assign({},window.dash_clientside,{rota:{sceneChanged:function(className){
    requestAnimationFrame(()=>{
      if(!state.map||!state.payload)return;
      state.map.resize();
      const features=state.latest.payload.features.filter(f=>(state.latest.payload.selectionMode==='line'?f.linha_id:f.id)===state.latest.selected);
      if(features.length)fit(features);else fitState();
    });
    return {layout:className};
  },render:async function(payload,selected,elevation,layers,fitCount,tiltCount,theme){
    if(!payload)return window.dash_clientside.no_update;
    const generation=++state.renderGeneration;
    try{
      // Keep the exact feature/geometry objects between recuts. Endpoint and
      // picking caches can reuse their work without removing a single vertex.
      if(payload.catalog)payload=await rotaMapCatalog.hydrate(payload);
      if(generation!==state.renderGeneration)return window.dash_clientside.no_update;
      // O KML permite inspecionar uma feição ou todos os desenhos de uma linha.
      if(selected?.kind==='line'){
        if(state.linePayloadSource!==payload){state.linePayloadSource=payload;state.linePayload={...payload,selectionMode:'line'};}
        payload=state.linePayload;selected=selected.linha_id;
      }
      state.latest={payload,selected,elevation,layers,fitCount,tiltCount,theme};
      await init();
      if(generation!==state.renderGeneration)return window.dash_clientside.no_update;
      return draw();
    }
    catch(error){
      if(generation!==state.renderGeneration)return window.dash_clientside.no_update;
      status('O mapa não iniciou. Atualize a página ou use a tabela. '+error.message);return {ready:false};
    }
  }}});
})();
