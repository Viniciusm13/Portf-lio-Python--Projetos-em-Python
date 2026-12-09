/* Accessible route chooser. Only explicit Ctrl/Command clicks open it. */
(function(root){
  'use strict';
  function direction(feature){
    if(feature.colorKey)return feature.colorKey;
    const suffix=String(feature.linha_sentido||'').match(/[_-]([IV])$/)?.[1];
    return suffix==='I'?'Ida':suffix==='V'?'Volta':'Sem sentido';
  }
  function create(container,onSelect,onPreview=()=>{}){
    const host=container.closest('.map-scene')||container;
    let panel=null,previousFocus=null,previewed=null;
    const setPreview=feature=>{previewed=feature;onPreview(feature);};
    const clearPreview=feature=>{if(previewed?.id===feature.id)setPreview(null);};
    const close=(restore=false)=>{
      if(!panel)return;
      const owned=panel.contains(document.activeElement);
      setPreview(null);panel.remove();panel=null;
      document.removeEventListener('pointerdown',outside,true);
      document.removeEventListener('keydown',keyboard,true);
      if(restore&&owned&&previousFocus?.isConnected)previousFocus.focus({preventScroll:true});
    };
    const outside=event=>{if(panel&&!panel.contains(event.target))close(false);};
    const keyboard=event=>{
      if(!panel)return;
      if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close(true);return;}
      if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key)||!panel.contains(event.target))return;
      const options=[...panel.querySelectorAll('.route-picker-option')];
      if(!options.length)return;
      event.preventDefault();
      const current=options.indexOf(document.activeElement);
      const index=event.key==='Home'?0:event.key==='End'?options.length-1:
        event.key==='ArrowDown'?(current+1)%options.length:(current<0?options.length-1:(current-1+options.length)%options.length);
      options[index].focus({preventScroll:true});options[index].scrollIntoView({block:'nearest'});
    };
    const element=(tag,css,text)=>{const node=document.createElement(tag);node.className=css;if(text!==undefined)node.textContent=text;return node;};
    function open(point,features,colors){
      close();if(!features.length)return;
      previousFocus=document.activeElement;
      panel=element('section','route-picker');
      panel.setAttribute('role','dialog');panel.setAttribute('aria-label','Escolher rota neste ponto');
      const heading=element('div','route-picker-heading');
      const title=element('div','route-picker-title');
      title.append(element('strong','','Escolher rota'),element('span','',features.length+' '+(features.length===1?'traçado neste ponto':'traçados neste ponto')));
      const dismiss=element('button','route-picker-close','×');dismiss.type='button';dismiss.setAttribute('aria-label','Fechar lista de rotas');dismiss.addEventListener('click',()=>close(true));
      heading.append(title,dismiss);
      const list=element('ul','route-picker-list');
      for(const feature of features){
        const item=element('li','');
        const button=element('button','route-picker-option');button.type='button';button.dataset.routeId=feature.id;
        const line=feature.linha_id||'Linha não informada',sense=direction(feature);
        const source=feature.fonte==='MODELO'?'Modelo':feature.fonte||'Fonte não informada';
        const name=feature.nome||[feature.origem,feature.destino].filter(Boolean).join(' → ');
        const label=feature.feicao||'';
        button.setAttribute('aria-label',['Selecionar '+line,sense,source,label].filter(Boolean).join(' · '));
        const top=element('span','route-picker-main');
        const swatch=element('i','route-picker-swatch');swatch.style.background=colors[feature.colorKey||feature.fonte]||'#8ed4ff';swatch.setAttribute('aria-hidden','true');
        top.append(swatch,element('strong','',line),element('span','route-picker-source',source));
        button.append(top,element('span','route-picker-sense',sense));
        if(name)button.append(element('span','route-picker-name',name));
        if(label)button.append(element('span','route-picker-feature',label));
        button.title=[line,sense,source,name,label].filter(Boolean).join(' · ');
        button.addEventListener('mouseenter',()=>setPreview(feature));
        button.addEventListener('mouseleave',()=>clearPreview(feature));
        button.addEventListener('focus',()=>setPreview(feature));
        button.addEventListener('blur',()=>clearPreview(feature));
        button.addEventListener('click',event=>{event.stopPropagation();close();onSelect(feature);});
        item.append(button);list.append(item);
      }
      panel.append(heading,list,element('small','route-picker-footer','Passe o mouse para destacar · Esc para fechar'));
      for(const type of ['pointerdown','mousedown','click','dblclick','contextmenu','wheel'])panel.addEventListener(type,event=>event.stopPropagation());
      host.append(panel);
      const width=host.clientWidth,height=host.clientHeight;
      const origin=container.getBoundingClientRect(),parent=host.getBoundingClientRect();
      const left=Math.max(12,Math.min(point.x+origin.left-parent.left+14,width-panel.offsetWidth-12));
      const top=Math.max(12,Math.min(point.y+origin.top-parent.top+14,height-panel.offsetHeight-12));
      panel.style.left=left+'px';panel.style.top=top+'px';
      document.addEventListener('pointerdown',outside,true);document.addEventListener('keydown',keyboard,true);
      panel.querySelector('.route-picker-option')?.focus({preventScroll:true});
    }
    return {open,close,isOpen:()=>Boolean(panel),destroy:()=>close()};
  }
  if(typeof module==='object'&&module.exports)module.exports={direction};
  else root.rotaRoutePopup={create};
})(typeof window==='undefined'?globalThis:window);
