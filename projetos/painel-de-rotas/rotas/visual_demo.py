"""Uma única base inteiramente fictícia para visualizar as quatro abas.

Cidades são apenas âncoras visuais. Curvas, linhas, sentidos, cadastros e KM
são inventados; não representam estradas, serviços ou resultados de análise.
"""
from copy import deepcopy
import math
from .data import build_dataset
from .lines import build_inventory as line_inventory
from .kml import build_inventory as kml_inventory
from .model import build_inventory as model_inventory
from .totals import build_inventory as total_inventory

# Grade arbitrária para desenhar os exemplos sem usar localidades reais.
CITIES = {
    f"Localidade {i + 1:02}": (0.25 + (i % 6) * 0.6, 0.25 + (i // 6) * 0.6)
    for i in range(22)
}
nomes = tuple(CITIES)
CORRIDORS = [
    [nomes[i], nomes[(i + 1) % len(nomes)], nomes[(i + 7) % len(nomes)]]
    for i in range(16)
]
# Códigos deliberadamente fictícios: servem apenas para demonstrar o campo IBGE.
DEMO_IBGE={city:str(9901000+i) for i,city in enumerate(CITIES,1)}
DEMO_OPERATORS = tuple(f"Operadora fictícia {i:02}" for i in range(1, 5))


def geometry(n,source,direction):
    stops=CORRIDORS[(n-1)%len(CORRIDORS)];points=[]
    offset=(.012 if source=='KML' else -.012)+(n//17)*.018
    for start,end in zip(stops,stops[1:]):
        a,b=CITIES[start],CITIES[end]
        for step in range(20):
            t=step/20;wave=math.sin(t*math.pi)*math.sin(t*4*math.pi+n)*.018
            points.append([round(a[0]+(b[0]-a[0])*t+wave,6),round(a[1]+(b[1]-a[1])*t+offset+wave*.5,6)])
    x,y=CITIES[stops[-1]];points.append([x,round(y+offset,6)])
    if source in ('KML','MODELO'):
        # Separate fictional outbound/return paths perpendicular to each leg,
        # including north/south corridors. Imported geometries are untouched.
        separated=[];shift=.018 if direction=='I' else -.018
        for i,(x,y) in enumerate(points):
            a,b=points[max(0,i-1)],points[min(len(points)-1,i+1)]
            dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy) or 1
            separated.append([round(x-dy/length*shift,6),round(y+dx/length*shift,6)])
        points=separated
    if direction=='V':points.reverse()
    return {'type':'LineString','coordinates':points}


def make_visual_demo():
    key=lambda n:f'FIC-{n:03}'
    def meta(n):
        stops=CORRIDORS[(n-1)%len(CORRIDORS)]
        return dict(linha_id=key(n),nome=f'{stops[0]} → {stops[-1]} · fictícia',
                    origem=stops[0],destino=stops[-1],
                    cd_ibge_origem=DEMO_IBGE[stops[0]],cd_ibge_destino=DEMO_IBGE[stops[-1]],
                    operadora=DEMO_OPERATORS[(n-1)%len(DEMO_OPERATORS)],
                    itinerario=' → '.join(stops)+f' · percurso fictício {n:02}',
                    operacao='Urbano' if n%4==0 else 'Rodoviário',
                    situacao_cadastral='Ativa' if n<=28 else 'Inativa')
    reference=[meta(n) for n in range(1,37)]
    active=[meta(n) for n in range(1,29)]
    bank=[meta(n) for n in range(1,37) if n not in (9,18,27)]
    directions=[dict(linha_id=r['linha_id'],linha_sentido=r['linha_id']+'-'+d)
                for r in bank for d in ('I' if int(r['linha_id'][-3:])%7==0 else 'IV')]
    found=list(range(1,25))+[29,30,33,34]
    sources={n:(['KML','MODELO'] if n%3==0 else ['KML'] if n%3==1 else ['MODELO']) for n in found}
    kml_features=[];model_features=[];preparation={}
    for n in found:
        for source in sources[n]:
            for i,direction in enumerate('I' if n%5==0 else 'IV'):
                uid=f'{source}-FIC-{n:03}-{direction}'
                props=dict(meta(n),fonte=source,linha_sentido=key(n)+'-'+direction,
                    sentido=direction,km=round(32+n*4.7+i*1.3,1),cobertura='Exemplo fictício',network_analyst='',
                    observacao='DEMONSTRAÇÃO: trajeto, cadastro e quilometragem inventados.')
                geom=geometry(n,source,direction)
                feature=dict(type='Feature',id=uid,properties=props,geometry=geom)
                if source=='MODELO':
                    if (n+i)%7==0:props['linha_sentido']=''
                    model_features.append(feature)
                else:
                    sense=props.pop('linha_sentido');props.pop('sentido')
                    props.update(arquivo=['litoral_ficticio.kml','interior_ficticio.kml','oeste_ficticio.kml'][n%3],
                                 sentido_origem=direction if (n+i)%4 else '')
                    result={'linha_sentido':sense if (n+i)%5 else ''}
                    # FIC-004: ida KML confirmada, volta prevista no banco mas ausente,
                    # e um segundo traçado KML que ainda não foi associado a um sentido.
                    if n==4:
                        props['sentido_origem']='I' if direction=='I' else ''
                        result['linha_sentido']=sense if direction=='I' else ''
                    if geom and (n+i)%3:
                        route=deepcopy(feature);route['id']='DERIVADA-'+uid
                        route['properties'].update(feicao_origem=uid,linha_sentido=result['linha_sentido'])
                        route['geometry']['coordinates']=[[x+.003,y+.003] for x,y in geom['coordinates']]
                        result['route_feature']=route
                    preparation[uid]=result;kml_features.append(feature)
    kml=kml_inventory(kml_features,active,directions,{key(n) for n in found if 'MODELO' in sources[n]},preparation,bank_lines=bank)
    model=model_inventory(reference,active,{r['linha_id'] for r in kml if r['linha_id']},directions,model_features,bank_lines=bank)
    features=[];associations={}
    for r in kml:
        associations[str(len(features))]=r['linha_sentido'];features.append(deepcopy(r['original']))
    for r in model:
        for f in r['features']:
            sense=f['properties'].get('linha_sentido','')
            associations[str(len(features))]=sense if sense in r['senses'] else ''
            features.append(deepcopy(f))
    dataset=build_dataset(dict(type='FeatureCollection',features=features,rota_demo=True),
                          'Demonstração visual — linhas e trajetos inventados',demo=True)
    dataset['totals_reference']=dict(active_lines=[r['linha_id'] for r in active],bank_lines=[r['linha_id'] for r in bank],associations=associations)
    line_data=deepcopy(dataset);line_data['rows']=total_inventory(dataset)
    for r in line_data['rows']:r['raw_linha_sentido']=r['properties'].get('linha_sentido') or ''
    # Include all fictional reference lines, including those still absent in both sources.
    lines=line_inventory(active,bank,directions,line_data)
    lines.sort(key=lambda r:r['linha_id'])
    return dict(dataset=dataset,lines=lines,line_dataset=line_data,kml=kml,model=model)
