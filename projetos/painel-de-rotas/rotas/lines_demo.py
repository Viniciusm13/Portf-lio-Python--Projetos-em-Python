"""Cadastros e geometrias fictícios, com casos de conciliação intencionais."""
from copy import deepcopy
from .demo import demo_dataset
from .data import build_dataset
from .lines import build_inventory


def demo_line_inputs():
    templates = demo_dataset()['collection']['features'][:18]
    def line(n): return f'DEMO-{n:03}'
    def metadata(n):
        props = templates[((n-1)%9)*2]['properties']
        return dict(linha_id=line(n), nome=f"{props['origem']} → {props['destino']}", operacao=props['operacao'])
    active = [metadata(n) for n in range(1,15)]
    bank = [metadata(n) for n in [*range(1,13),15,16,18]]
    directions = [dict(linha_id=r['linha_id'], linha_sentido=r['linha_id']+'-'+s)
                  for r in bank if r['linha_id'] != line(9)
                  for s in (['I'] if r['linha_id']==line(18) else ['I','V'])]
    plan = {1:{'KML':'IV'}, 2:{'MODELO':'I'}, 3:{'KML':'IV'}, 4:{'KML':'I','MODELO':'V'},
            5:{'MODELO':'IV'}, 6:{'KML':'I'}, 7:{'KML':'IV','MODELO':'IV'},
            8:{'KML':'I','MODELO':'I'}, 9:{'KML':'IV'}, 10:{'MODELO':'IVC'},
            15:{'KML':'I'}, 16:{'MODELO':'IV'}, 17:{'KML':'I','MODELO':'V'}}
    features = []
    for n, sources in plan.items():
        for source, senses in sources.items():
            for sense in senses:
                feature = deepcopy(templates[((n-1)%9)*2+(sense=='V')])
                feature['id'] = f'line-demo-{n}-{source}-{sense}'
                feature['properties'].update(metadata(n), network_analyst='', linha_sentido=line(n)+'-'+sense,
                    sentido=sense, fonte=source, observacao='Cadastro, trajeto e valores fictícios para validar a estrutura.')
                offset = (.012 if source=='KML' else -.012) + (n//10)*.025
                feature['geometry']['coordinates'] = [[x,y+offset] for x,y in feature['geometry']['coordinates']]
                features.append(feature)
    alternative = deepcopy(next(f for f in features if f['id']=='line-demo-7-KML-I'))
    alternative['id'] = 'line-demo-7-KML-I-alternativa'
    alternative['geometry']['coordinates'] = [[x+.008,y+.008] for x,y in alternative['geometry']['coordinates']]
    features.append(alternative)
    dataset = build_dataset(dict(type='FeatureCollection',features=features,rota_demo=True),
                            'Demonstração de conciliação de linhas',demo=True)
    return active,bank,directions,dataset


def demo_line_inventory():
    active,bank,directions,dataset = demo_line_inputs()
    # Reuse exactly the same feições and explicit sense associations as Totals.
    # The seed above only creates the shared fictional inputs, never a separate view.
    from .totals_demo import demo_totals_dataset
    from .totals import build_inventory as consolidated_inventory
    dataset = demo_totals_dataset()
    resolved = consolidated_inventory(dataset)
    for row in resolved:
        row['raw_linha_sentido'] = row['properties'].get('linha_sentido') or ''
    dataset['rows'] = resolved
    return build_inventory(active,bank,directions,dataset), dataset
