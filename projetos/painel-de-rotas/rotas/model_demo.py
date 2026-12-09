"""A mesma referência fictícia de linhas e desenhos usada na primeira aba."""
from .lines_demo import demo_line_inputs
from .model import build_inventory


def demo_model_inventory():
    active,bank,directions,dataset=demo_line_inputs()
    reference={r['linha_id']:r for r in bank}
    reference.update({r['linha_id']:r for r in active})
    features=dataset['collection']['features']
    for feature in features:
        props=feature['properties']
        reference.setdefault(props['linha_id'],props)
    kml={f['properties']['linha_id'] for f in features if f['properties']['fonte']=='KML'}
    model=[f for f in features if f['properties']['fonte']=='MODELO']
    return build_inventory(list(reference.values()),active,kml,directions,model,bank_lines=bank)
