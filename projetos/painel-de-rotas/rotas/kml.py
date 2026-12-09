"""Inventário de feições KML e resultados preparados, independente do Dash/ArcPy."""
from copy import deepcopy
from collections import Counter
import csv
import io
import json
from .data import validate_geometry
from .table_filters import normalized_text

ROUTE_LABELS = {'generated':'Rota gerada', 'pending':'Não processada', 'failed':'Falhou', 'absent':'Sem rota derivada'}
ACTIVE_LABELS = {'yes':'Na lista de ativas', 'no':'Fora da lista', 'unknown':'Sem linha identificada'}
COLORS = {'KML':'#2bcac0', 'Rota derivada':'#40c548'}
DIRECTION_COLORS = {'Ida':'#23d8c7', 'Volta':'#ff65b3', 'Sem sentido':'#ffb347'}


def build_inventory(features, active_lines, bank_directions, model_lines, processing, bank_lines=None):
    """Processing is explicitly keyed by source feature ID, never by linha_id.

    A supplied direction is not proof of a match to the bank. Route generation is
    another independent result. This view does not run or emulate Network Analyst.
    """
    active = {r['linha_id'] for r in active_lines if r.get('linha_id')}
    model = set(model_lines)
    directions = {(r['linha_id'],r['linha_sentido']) for r in bank_directions}
    # Cadastro de linha e cadastro de sentido são referências independentes.
    bank = None if bank_lines is None else {r['linha_id'] for r in bank_lines if r.get('linha_id')}
    records, seen = [], set()
    for feature in features:
        key = feature['id']
        if not isinstance(key,str) or not key or key in seen:
            raise ValueError('Cada feição KML precisa de um ID textual único.')
        seen.add(key)
        props = feature.get('properties') or {}
        line = props.get('linha_id') or ''
        if not isinstance(line,str):
            raise ValueError('linha_id deve ser textual, preservando zeros à esquerda.')
        result = processing.get(key,{})
        route_status = result.get('route_status', 'generated' if result.get('route_feature') else 'absent')
        if route_status not in ROUTE_LABELS:
            raise ValueError('Situação de rota desconhecida: '+str(route_status))
        candidate = result.get('linha_sentido') or ''
        candidates = result.get('linhas_sentido', [])
        if not isinstance(candidates,(list,tuple)) or any(not isinstance(s,str) for s in candidates):
            raise ValueError('linhas_sentido deve ser uma lista de identificadores textuais: '+key)
        matched_senses = sorted({s for s in [candidate,*candidates] if s and (line,s) in directions})
        matched = bool(matched_senses)
        route = deepcopy(result.get('route_feature'))
        route_drawable = bool(route and validate_geometry(route.get('geometry')))
        if route_status == 'generated' and not route_drawable:
            raise ValueError('Uma rota gerada deve ter geometria linear válida: '+key)
        if route_status != 'generated' and route is not None:
            raise ValueError('Resultado de rota incompatível com a situação: '+key)
        indicated = str(props.get('sentido_origem') or '').strip()
        records.append(dict(id=key, linha_id=line, nome=props.get('nome') or 'Sem nome',
            arquivo=props.get('arquivo') or 'Não informado',
            active_state=('unknown' if not line else 'yes' if line in active else 'no'),
            bank_state=('unknown' if not line or bank is None else 'yes' if line in bank else 'no'),
            match=('unassigned' if not line else 'both' if line in model else 'only_kml'),
            indicated=bool(indicated), sentido_origem=indicated, identified=matched,
            linha_sentido=' / '.join(matched_senses), linhas_sentido=matched_senses, candidate=candidate,
            route_status=route_status, reason=result.get('motivo') or '',
            original=deepcopy(feature), route=route,
            drawable=bool(validate_geometry(feature.get('geometry')))))
    return records


def identified_directions(record):
    """Sentidos canônicos da própria feição; nunca herdados de outra feição da linha."""
    line=record['linha_id']
    if not line or not record['identified']:
        return set()
    senses=record.get('linhas_sentido', [record['linha_sentido']])
    return {direction for direction in ('I','V') if line+'-'+direction in senses}


def dashboard_records(records):
    """A análise KML admite somente feições com linha_id e geometria linear válida."""
    return [r for r in records if r['linha_id'].strip() and validate_geometry(r['original'].get('geometry'))]


def feature_direction_group(record):
    senses=identified_directions(record)
    return 'both' if senses=={'I','V'} else 'only_I' if 'I' in senses else 'only_V' if 'V' in senses else 'none'


def direction_line_groups(records):
    """Partição das linhas do recorte pelos sentidos I/V identificados."""
    lines={r['linha_id'] for r in records if r['linha_id']}
    ida={r['linha_id'] for r in records if 'I' in identified_directions(r)}
    volta={r['linha_id'] for r in records if 'V' in identified_directions(r)}
    return {'only_I':ida-volta, 'only_V':volta-ida, 'both':ida&volta, 'none':lines-(ida|volta)}


def filter_inventory(records, search='', active='all', route='all', indicated='all', identified='all', match='all', bank='all', sense='all', feature_sense='all', operation='all', source='all'):
    term = normalized_text(search).strip()
    result=[]
    for r in records:
        if source!='all' and r.get('fonte')!=source: continue
        if term and term not in normalized_text(' '.join(str(r[k]) for k in ('id','linha_id','nome','arquivo','linha_sentido','sentido_origem'))): continue
        if active!='all' and r['active_state']!=active: continue
        if route in ('yes','no') and r['drawable'] != (route=='yes'): continue
        if route=='unrouted' and r['route_status']=='generated': continue
        if route not in ('all','unrouted','yes','no') and r['route_status']!=route: continue
        if indicated!='all' and r['indicated']!=(indicated=='yes'): continue
        if identified!='all' and r['identified']!=(identified=='yes'): continue
        if match=='known' and not r['linha_id']: continue
        if match not in ('all','known') and r['match']!=match: continue
        if bank!='all' and r.get('bank_state','unknown')!=bank: continue
        if operation!='all' and r.get('operacao')!=operation: continue
        result.append(r)
    # As ações por sentido selecionam as linhas do recorte, com suas feições.
    if sense!='all':
        groups=direction_line_groups(result)
        if sense in groups:
            sense_lines=groups[sense]
        else:
            # Mantém os filtros inclusivos para integrações anteriores.
            sense_lines={r['linha_id'] for r in result if r['linha_id'] and (
                (sense=='unknown' and not r['identified']) or
                (sense in ('I','V') and sense in identified_directions(r)))}
        result=[r for r in result if r['linha_id'] in sense_lines]
    # Diferentemente do filtro de linhas, retorna somente as feições deste grupo.
    if feature_sense!='all':
        result=[r for r in result if feature_direction_group(r)==feature_sense]
    return result


def summarize(records):
    lines={r['linha_id'] for r in records if r['linha_id']}
    groups=direction_line_groups(records)
    generated=sum(r['route_status']=='generated' for r in records)
    drawn=sum(r['drawable'] for r in records)
    feature_groups=Counter(feature_direction_group(r) for r in records)
    return dict(total=len(records),lines=len(lines),drawn=drawn,undrawn=len(records)-drawn,generated=generated,unrouted=len(records)-generated,
        pending=sum(r['route_status']=='pending' for r in records),failed=sum(r['route_status']=='failed' for r in records),
        active=len({r['linha_id'] for r in records if r['active_state']=='yes'}),
        outside=len({r['linha_id'] for r in records if r['active_state']=='no'}),
        only_kml=len({r['linha_id'] for r in records if r['match']=='only_kml'}),
        both=len({r['linha_id'] for r in records if r['match']=='both'}),
        only_model=len({r['linha_id'] for r in records if r['match']=='only_model'}),
        unassigned=sum(not r['linha_id'] for r in records),
        ida=len(groups['only_I']|groups['both']),volta=len(groups['only_V']|groups['both']),
        only_ida=len(groups['only_I']),only_volta=len(groups['only_V']),
        both_directions=len(groups['both']),no_direction=len(groups['none']),
        features_only_ida=feature_groups['only_I'],features_only_volta=feature_groups['only_V'],
        features_both_directions=feature_groups['both'],features_no_direction=feature_groups['none'],
        unknown_sense_lines=len({r['linha_id'] for r in records if r['linha_id'] and not r['identified']}),
        bank=len({r['linha_id'] for r in records if r['linha_id'] and r.get('bank_state')=='yes'}),
        outside_bank=len({r['linha_id'] for r in records if r['linha_id'] and r.get('bank_state')=='no'}),
        unknown_bank=len({r['linha_id'] for r in records if r['linha_id'] and r.get('bank_state','unknown')=='unknown'}),
        indicated=sum(r['indicated'] for r in records),identified=sum(r['identified'] for r in records),
        percent=drawn/len(records)*100 if records else None)


def table_rows(records):
    return [dict(id=r['id'],feicao=r['id'],linha_id=r['linha_id'] or 'Não identificada',nome=r['nome'],
        arquivo=r['arquivo'],ativa=ACTIVE_LABELS[r['active_state']],rota=ROUTE_LABELS[r['route_status']],
        banco={'yes':'Presente','no':'Ausente','unknown':'Sem referência'}.get(r.get('bank_state'),'Sem referência'),
        indicado=r['sentido_origem'] or 'Não informado',identificado='Sim' if r['identified'] else 'Não',
        linha_sentido=r['linha_sentido'] or 'Não identificado',motivo=r['reason'] or '—') for r in records]


def map_payload(records, mode='original', visible_directions=None, source_name=None):
    features=[]
    source=source_name or ('KML' if mode=='original' else 'Rota derivada')
    colors=dict(DIRECTION_COLORS)
    for r in records:
        feature=r['original'] if mode=='original' else r['route']
        if feature and validate_geometry(feature.get('geometry')):
            senses=identified_directions(r)
            direction='Ida e volta' if senses=={'I','V'} else 'Ida' if 'I' in senses else 'Volta' if 'V' in senses else 'Sem sentido'
            if direction=='Ida e volta': colors[direction]='#68d790'
            if visible_directions is not None and direction not in visible_directions:
                continue
            features.append(dict(id=r['id'],geometry=deepcopy(feature['geometry']),linha_id=r['linha_id'],
                linha_sentido=r['linha_sentido'],fonte=r.get('fonte',source),colorKey=direction,
                nome=r.get('nome',''),origem=feature.get('properties',{}).get('origem',''),destino=feature.get('properties',{}).get('destino',''),
                feicao=feature.get('properties',{}).get('Name') or r.get('feicao') or feature.get('id') or r['id'],km=feature.get('properties',{}).get('KM_GEOM',feature.get('properties',{}).get('km')),operacao=r.get('operacao','')))
    return dict(features=features,colors=colors,selectionMode='feature',colorBy='direction',fingerprint=source.lower()+'-demo-'+mode,
        emptyMessage='Nenhuma feição visível. Confira os sentidos ligados na legenda e os filtros.' if visible_directions is not None else
        'Nenhuma '+('feição KML com geometria' if mode=='original' else 'rota derivada')+' neste recorte. Consulte os filtros e a tabela.')


def export_csv(records):
    fields=['feicao','linha_id','nome','arquivo','ativa','rota','indicado','identificado','linha_sentido','motivo']
    output=io.StringIO(newline='');writer=csv.DictWriter(output,fields,delimiter=';',extrasaction='ignore')
    writer.writeheader()
    for row in table_rows(records):
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for k,v in row.items()})
    return '\ufeff'+output.getvalue()


def export_geojson(records,mode='original',demo=True):
    from .real_data import original_feature
    features=[original_feature(r) if mode=='original' else deepcopy(r['route']) for r in records if mode=='original' or r['route']]
    return json.dumps(dict(type='FeatureCollection',features=features,rota_demo=demo),ensure_ascii=False,allow_nan=False)


def drawing_table_rows(records):
    """Uma feição KML por registro, sempre com traçado."""
    return [dict({k:v for k,v in row.items() if k not in ('motivo','rota')},feicao=record.get('feicao',row['feicao']),fonte=record.get('fonte',''),operacao=record.get('operacao','Não informada'))
            for row,record in zip(table_rows(records),records)]


def export_analysis(records,source_name='KML'):
    fields=['feicao','linha_id','nome','arquivo' if source_name=='KML' else 'operacao','ativa','banco','indicado','identificado','linha_sentido']
    if source_name=='TOTAL': fields=['feicao','linha_id','fonte','nome','arquivo','operacao','ativa','banco','indicado','identificado','linha_sentido']
    output=io.StringIO(newline='');writer=csv.DictWriter(output,fields,delimiter=';',extrasaction='ignore')
    writer.writeheader()
    for row in drawing_table_rows(records):
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for k,v in row.items()})
    return '\ufeff'+output.getvalue()
