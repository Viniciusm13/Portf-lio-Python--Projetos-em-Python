"""Consulta por linha_id: existe rota desenhada no modelo, sim ou não.

A referência de linhas é explícita e independente das geometrias. Nenhum
resultado de processamento ou atributo de pontos participa dessa classificação.
"""
from collections import defaultdict
from copy import deepcopy
import csv
import io
import json
from .data import validate_geometry

COLORS = {'MODELO':'#dda71f'}


def line_id(value):
    if not isinstance(value,str) or not value:
        raise ValueError('linha_id precisa ser um texto não vazio, preservando zeros.')
    return value


def build_inventory(reference_lines, active_lines, kml_lines, bank_directions, features, bank_lines=None):
    reference={}
    for row in reference_lines:
        key=line_id(row['linha_id'])
        if key in reference:
            raise ValueError('linha_id repetida na referência do modelo: '+key)
        reference[key]=row
    active={line_id(r['linha_id']) for r in active_lines}
    kml={line_id(key) for key in kml_lines}
    directions={(r['linha_id'],r['linha_sentido']) for r in bank_directions}
    bank=None if bank_lines is None else {line_id(r['linha_id']) for r in bank_lines}
    grouped=defaultdict(list);seen=set()
    for feature in features:
        props=feature.get('properties') or {}
        key=line_id(props.get('linha_id'))
        uid=feature.get('id')
        if not isinstance(uid,str) or not uid or uid in seen:
            raise ValueError('Cada feição do modelo precisa de um ID textual único.')
        seen.add(uid)
        reference.setdefault(key,props)
        if validate_geometry(feature.get('geometry')):
            grouped[key].append(deepcopy(feature))
    records=[]
    for key,meta in sorted(reference.items()):
        drawings=grouped[key]
        identified=[f for f in drawings if (key,f.get('properties',{}).get('linha_sentido')) in directions]
        records.append(dict(id=key,linha_id=key,nome=meta.get('nome') or 'Nome não informado',
            operacao=meta.get('operacao') or 'Não informada',active=key in active,kml=key in kml,
            bank_state='unknown' if bank is None else 'yes' if key in bank else 'no',
            drawn=bool(drawings),features=drawings,identified=len(identified),
            unidentified=len(drawings)-len(identified),
            senses=sorted({f['properties']['linha_sentido'] for f in identified})))
    return records


def analysis_features(records):
    """Adapt model drawings to the shared source-analysis schema, without changing them.

    Reference lines without drawings remain in the line inventory. This view
    counts drawings and their distinct line IDs, exactly as the KML view does.
    The legacy match key 'only_kml' means exclusive to the current source here.
    """
    features=[]
    for line in records:
        for feature in line['features']:
            if not validate_geometry(feature.get('geometry')):continue
            props=feature.get('properties') or {}
            candidate=props.get('linha_sentido') or ''
            matched=[candidate] if candidate in line['senses'] else []
            indicated=str(props.get('sentido_origem') or props.get('sentido') or candidate)
            features.append(dict(id=feature['id'],linha_id=line['linha_id'],nome=line['nome'],
                operacao=line['operacao'],arquivo=props.get('arquivo') or 'Não informado',
                active_state='yes' if line['active'] else 'no',bank_state=line.get('bank_state','unknown'),
                match='both' if line['kml'] else 'only_kml',
                indicated=bool(indicated),sentido_origem=indicated,identified=bool(matched),
                linha_sentido=' / '.join(matched),linhas_sentido=matched,candidate=candidate,
                original=deepcopy(feature),drawable=True,route=None,route_status='absent',reason=''))
    return features


def filter_inventory(records,search='',active='all',drawn='all',operation='all',kml='all',sense='all'):
    term=(search or '').strip().casefold()
    result=[]
    for r in records:
        if term and term not in ' '.join([r['linha_id'],r['nome'],r['operacao'],*r['senses']]).casefold(): continue
        if active!='all' and r['active']!=(active=='yes'): continue
        if drawn!='all' and r['drawn']!=(drawn=='yes'): continue
        if operation!='all' and r['operacao']!=operation: continue
        if kml!='all' and r['kml']!=(kml=='yes'): continue
        if sense=='yes' and not r['identified']: continue
        if sense=='no' and not r['unidentified']: continue
        result.append(r)
    return result


def summarize(records):
    drawn=sum(r['drawn'] for r in records)
    return dict(total=len(records),drawn=drawn,undrawn=len(records)-drawn,
        features=sum(len(r['features']) for r in records),active=sum(r['active'] for r in records),
        active_drawn=sum(r['active'] and r['drawn'] for r in records),
        active_undrawn=sum(r['active'] and not r['drawn'] for r in records),
        outside=sum(not r['active'] for r in records),
        only_model=sum(r['drawn'] and not r['kml'] for r in records),
        both=sum(r['drawn'] and r['kml'] for r in records),
        identified=sum(r['identified'] for r in records),unidentified=sum(r['unidentified'] for r in records))


def table_rows(records):
    return [dict(id=r['id'],linha_id=r['linha_id'],nome=r['nome'],operacao=r['operacao'],
        ativa='Na lista' if r['active'] else 'Fora da lista',rota='Sim' if r['drawn'] else 'Não',
        kml='Sim' if r['kml'] else 'Não',feicoes=len(r['features']),
        sentidos=', '.join(r['senses']) or '—',sem_sentido=r['unidentified']) for r in records]


def map_payload(records):
    features=[]
    for r in records:
        for f in r['features']:
            p=f.get('properties') or {}
            features.append(dict(id=f['id'],linha_id=r['linha_id'],geometry=deepcopy(f['geometry']),
                linha_sentido=p.get('linha_sentido') if p.get('linha_sentido') in r['senses'] else '',fonte='MODELO',operacao=r['operacao'],km=p.get('km')))
    return dict(features=features,colors=COLORS,selectionMode='line',fingerprint='model-demo',
        emptyMessage='Nenhuma rota desenhada no modelo neste recorte. As linhas podem ser consultadas na tabela.')


def export_csv(records):
    fields=['linha_id','nome','operacao','ativa','rota','kml','feicoes','sentidos','sem_sentido']
    output=io.StringIO(newline='');writer=csv.DictWriter(output,fields,delimiter=';',extrasaction='ignore')
    writer.writeheader()
    for row in table_rows(records):
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for k,v in row.items()})
    return '\ufeff'+output.getvalue()


def export_geojson(records):
    return json.dumps(dict(type='FeatureCollection',features=[deepcopy(f) for r in records for f in r['features']],rota_demo=True),ensure_ascii=False,allow_nan=False)
