"""Feições KML fictícias e resultados ilustrativos de preparação."""
from copy import deepcopy
from .lines_demo import demo_line_inputs
from .kml import build_inventory


def demo_kml_inventory():
    active,bank,directions,dataset=demo_line_inputs()
    features=[];processing={}
    originals=[f for f in dataset['collection']['features'] if f['properties']['fonte']=='KML']
    # Two extra examples have no linha_id, so they do not inflate line counts.
    extras=[deepcopy(originals[0]),deepcopy(originals[3])]
    for f in extras:
        f['properties']['linha_id']='';f['properties']['linha_sentido']=''
    extras[0]['properties']['nome']='Trajeto sem linha associada'
    extras[1]['properties']['nome']='Registro sem geometria'
    extras[1]['geometry']=None
    generated={1,2,3,5,7,8,10,12,14}
    indicated={1,2,4,5,6,8,10,12,13,15}
    identified={1,2,3,4,5,7,8,9,12,14}
    for n,original in enumerate(originals+extras,1):
        feature=deepcopy(original);props=feature['properties'];key=f'KML-{n:03}'
        candidate=props.pop('linha_sentido','');sense=props.pop('sentido','')
        feature['id']=key
        props.update(arquivo=['litoral_demo.kml','serra_demo.kml','oeste_demo.kml'][(n-1)%3],
            sentido_origem=sense if n in indicated else '',
            observacao='Feição fictícia. Resultados de identificação e geração de rota são ilustrativos.')
        features.append(feature)
        result=dict(linha_sentido=candidate if n in identified else '')
        if n in generated:
            route=deepcopy(feature);route['id']='rota-'+key
            route['properties'].update(feicao_origem=key,linha_sentido=result['linha_sentido'],
                resultado='Rota derivada fictícia para demonstração.')
            route['geometry']['coordinates']=[[x+.004,y-.003] for x,y in route['geometry']['coordinates']]
            result['route_feature']=route
        processing[key]=result
    model_lines={r['linha_id'] for r in dataset['rows'] if r['fonte']=='MODELO'}
    return build_inventory(features,active,directions,model_lines,processing,bank_lines=bank)
