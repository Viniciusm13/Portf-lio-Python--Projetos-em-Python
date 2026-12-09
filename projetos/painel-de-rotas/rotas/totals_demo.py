"""União das 16 feições KML e 13 feições do modelo já mostradas nas abas."""
from copy import deepcopy
from .data import build_dataset
from .kml_demo import demo_kml_inventory
from .model_demo import demo_model_inventory
from .lines_demo import demo_line_inputs


def demo_totals_dataset():
    features=[];associations={}
    for r in demo_kml_inventory():
        associations[str(len(features))]=r['linha_sentido']
        features.append(deepcopy(r['original']))
    for r in demo_model_inventory():
        for f in r['features']:
            sense=f['properties'].get('linha_sentido','')
            associations[str(len(features))]=sense if sense in r['senses'] else ''
            features.append(deepcopy(f))
    dataset=build_dataset(dict(type='FeatureCollection',features=features,rota_demo=True),'KML e modelo — conjunto fictício consolidado',demo=True)
    active,_,_,_=demo_line_inputs()
    dataset['totals_reference']=dict(active_lines=[r['linha_id'] for r in active],associations=associations)
    return dataset
