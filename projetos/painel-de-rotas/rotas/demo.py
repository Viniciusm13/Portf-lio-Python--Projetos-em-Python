"""Trajetos sintéticos. Não representam linhas reais."""
import math
import copy
from .data import build_dataset

def demo_dataset():
    from .visual_demo import CITIES, CORRIDORS
    cities = CITIES
    corridors = CORRIDORS[:9]
    features = []
    for n, stops in enumerate(corridors):
        for direction in ('I','V'):
            points = []
            for start, end in zip(stops, stops[1:]):
                a, b = cities[start], cities[end]
                for step in range(16):
                    t = step / 16
                    bend = math.sin(t * math.pi) * .055 * math.sin(t * math.pi * 4 + n)
                    points.append([round(a[0]+(b[0]-a[0])*t+bend,6),round(a[1]+(b[1]-a[1])*t+bend*.5,6)])
            points.append(list(cities[stops[-1]]))
            if direction == 'V': points.reverse()
            features.append(dict(type='Feature',id=f'demo-{n}-{direction}',geometry=dict(type='LineString',coordinates=points),
                properties=dict(linha_id=f'DEMO-{n+1:03}',linha_sentido=f'DEMO-{n+1:03}-{direction}',sentido=direction,
                fonte=['MODELO','PONTOS MANUAIS','KML'][n%3],operacao=['Rodoviário','Urbano'][n%2],
                km=round(47.5+n*17.32+(2 if direction=='V' else 0),2),cobertura=['Completa','Parcial','Sem avaliação'][n%3],
                network_analyst=['Sucesso','Falha','Sem viagem'][n%3],origem=stops[0] if direction=='I' else stops[-1],
                destino=stops[-1] if direction=='I' else stops[0],observacao='Dado sintético. Trajeto e indicadores ilustrativos.')))
    alternate=copy.deepcopy(features[0]); alternate['id']='demo-alternativa'
    alternate['properties'].update(fonte='KML',km=48.2)
    alternate['geometry']['coordinates']=[[x,y+.035] for x,y in alternate['geometry']['coordinates']]
    features.append(alternate)
    return build_dataset(dict(type='FeatureCollection',features=features,rota_demo=True),'Amostra de interface • região ilustrativa',demo=True)
