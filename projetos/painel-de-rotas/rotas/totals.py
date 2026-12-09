"""Consulta consolidada por feição, sem deduplicar ou alterar geometrias."""
from collections import defaultdict,Counter
from copy import deepcopy
import csv
import io
from .data import value_text

COLORS={'KML':'#2bcac0','MODELO':'#dda71f'}
ACTIVE_LABELS={'yes':'Na lista','no':'Fora da lista','unknown':'Sem referência','unassigned':'Sem linha_id'}
PRESENCE_LABELS={'only_kml':'Somente KML','only_model':'Somente modelo','both':'Nas duas fontes','other':'Outras fontes','unassigned':'Sem linha_id'}


def build_inventory(dataset):
    # These references are explicit. A bank table is not assumed to be an active list.
    reference=dataset.get('totals_reference',{})
    active=reference.get('active_lines')
    active=set(active) if active is not None else None
    associations=reference.get('associations',{})
    sources=defaultdict(set)
    for row in dataset['rows']:
        if row['linha_id']: sources[row['linha_id']].add(row['fonte'])
    records=[]
    for row in dataset['rows']:
        line=row['linha_id'];seen=sources.get(line,set())
        presence=('unassigned' if not line else 'only_kml' if seen=={'KML'} else
            'only_model' if seen=={'MODELO'} else 'both' if seen=={'KML','MODELO'} else 'other')
        sense=associations.get(str(row['index']),row['linha_sentido']) if line else ''
        identified=bool(sense)
        original=dataset['collection']['features'][row['index']]
        props=row['properties']
        name=props.get('nome') or ' → '.join(str(props[k]) for k in ('origem','destino') if props.get(k))
        records.append(dict(row,id=row['id'],feicao=value_text(original.get('id')) or f'Feição {row["index"]+1:04}',
            nome=name or 'Trajeto não informado',linha_sentido=sense,
            active_state='unassigned' if not line else 'unknown' if active is None else 'yes' if line in active else 'no',
            presence=presence,identified=identified,drawn_sense=bool(row['drawable'] and identified)))
    return records


def filter_inventory(records,search='',source='all',active='all',operation='all',identified='all',drawing='all',presence='all',coverage='all',network='all',repeated=False):
    term=(search or '').strip().casefold();result=[]
    counts=Counter(r['linha_sentido'] for r in records if r['linha_sentido'])
    for r in records:
        text=' '.join([r['feicao'],r['linha_id'],r['linha_sentido'],r['nome'],*[value_text(v) for v in r['properties'].values()]])
        if term and term not in text.casefold(): continue
        if source!='all' and r['fonte']!=source: continue
        if active=='known' and not r['linha_id']: continue
        if active not in ('all','known') and r['active_state']!=active: continue
        if operation!='all' and r['operacao']!=operation: continue
        if identified!='all' and r['identified']!=(identified=='yes'): continue
        if drawing!='all' and r['drawn_sense']!=(drawing=='yes'): continue
        if presence!='all' and r['presence']!=presence: continue
        if coverage!='all' and r['cobertura']!=coverage: continue
        if network!='all' and r['network_analyst']!=network: continue
        if repeated and (not r['linha_sentido'] or counts[r['linha_sentido']]<2): continue
        result.append(r)
    return result


def summarize(records):
    def distinct(predicate): return len({r['linha_id'] for r in records if r['linha_id'] and predicate(r)})
    return dict(total=len(records),lines=distinct(lambda r:True),
        active=distinct(lambda r:r['active_state']=='yes'),outside=distinct(lambda r:r['active_state']=='no'),
        unknown=distinct(lambda r:r['active_state']=='unknown'),
        only_kml=distinct(lambda r:r['presence']=='only_kml'),only_model=distinct(lambda r:r['presence']=='only_model'),
        both=distinct(lambda r:r['presence']=='both'),other=distinct(lambda r:r['presence']=='other'),
        kml=sum(r['fonte']=='KML' for r in records),model=sum(r['fonte']=='MODELO' for r in records),
        other_features=sum(r['fonte'] not in COLORS for r in records),
        identified=sum(r['identified'] for r in records),drawn_sense=sum(r['drawn_sense'] for r in records),
        unidentified=sum(not r['identified'] for r in records),unassigned=sum(not r['linha_id'] for r in records),
        drawable=sum(r['drawable'] for r in records))


def table_rows(records):
    return [dict(id=r['id'],feicao=r['feicao'],linha_id=r['linha_id'] or 'Sem linha_id',nome=r['nome'],fonte=r['fonte'] or 'Não informada',
        ativa=ACTIVE_LABELS[r['active_state']],identificado='Sim' if r['identified'] else 'Não',
        desenho_sentido='Sim' if r['drawn_sense'] else 'Não',linha_sentido=r['linha_sentido'] or 'Não identificado',
        desenho='Sim' if r['drawable'] else 'Não',presenca=PRESENCE_LABELS[r['presence']],
        operacao=r['operacao'],km=r['km'],cobertura=r['cobertura'],network_analyst=r['network_analyst']) for r in records]


def map_payload(records,dataset):
    sources=sorted({r['fonte'] for r in dataset['rows']})
    colors={source:COLORS.get(source,['#b49af4','#82c8b4','#e48ba6'][i%3]) for i,source in enumerate(sources)}
    features=[dict(id=r['id'],geometry=deepcopy(dataset['collection']['features'][r['index']]['geometry']),
        linha_id=r['linha_id'],linha_sentido=r['linha_sentido'],fonte=r['fonte'],km=r['km'],operacao=r['operacao']) for r in records if r['drawable']]
    return dict(features=features,colors=colors,selectionMode='feature',fingerprint=dataset['fingerprint'],
        emptyMessage='Nenhuma geometria de rota disponível neste recorte. Consulte as feições na tabela.')


def export_analysis(records):
    fields=['feicao','linha_id','nome','fonte','ativa','identificado','desenho_sentido','linha_sentido','desenho','presenca','operacao','km','cobertura','network_analyst']
    out=io.StringIO(newline='');writer=csv.DictWriter(out,fields,delimiter=';',extrasaction='ignore')
    writer.writeheader()
    for row in table_rows(records):
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for k,v in row.items()})
    return '\ufeff'+out.getvalue()
