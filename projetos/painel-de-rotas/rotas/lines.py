"""Conciliação por linha_id, independente da interface e sem regras ArcGIS.

Os quatro insumos são explícitos; nenhum cadastro é inferido de uma geometria.
Os IDs textuais são comparados exatamente, preservando zeros e separadores.
"""
from collections import defaultdict
import csv
import io
from .table_filters import normalized_text

SOURCES = ('KML', 'MODELO')
COLORS = {'KML': '#2bcac0', 'MODELO': '#dda71f'}
SENSE_LABELS = {'complete': 'Todos os sentidos identificados', 'partial': 'Só parte dos sentidos identificada',
                'none': 'Nenhum sentido identificado', 'no_reference': 'Sem sentidos cadastrados no banco'}
SENSE_FILTERS = {
    'bank_no_ida': 'Banco · Sem ida cadastrada',
    'bank_no_volta': 'Banco · Sem volta cadastrada',
    'bank_no_senses': 'Banco · Sem nenhum sentido cadastrado',
    **{f'coverage_{direction}_{category}': f'{label} · {name}'
       for direction,label in [('I','Ida'),('V','Volta')]
       for category,name in [('only_kml','Só KML'),('both','KML e modelo'),
                             ('only_model','Só modelo'),('missing','Sentido ainda não encontrado')]},
}
METADATA_FIELDS = ('nome','origem','destino','cd_ibge_origem','cd_ibge_destino','operadora',
                   'itinerario','operacao','situacao_cadastral')
REGISTRY_COLUMNS = [
    ('linha_id','Identificação','Linha ID'),('nome','Identificação','Nome da linha'),
    ('situacao_cadastral','Cadastro','Situação informada'),('ativa','Cadastro','Lista de ativas'),('banco','Cadastro','Banco'),
    ('origem','Origem e destino','Origem'),('cd_ibge_origem','Origem e destino','IBGE origem'),
    ('destino','Origem e destino','Destino'),('cd_ibge_destino','Origem e destino','IBGE destino'),
    ('operadora','Operação e itinerário','Operadora'),('operacao','Operação e itinerário','Operação'),
    ('itinerario','Operação e itinerário','Itinerário'),
    ('kml','Fontes e feições','No KML'),('modelo','Fontes e feições','No modelo'),
    ('feicoes_kml','Fontes e feições','Feições KML'),('feicoes_modelo','Fontes e feições','Feições modelo'),
    ('feicoes','Fontes e feições','Feições totais'),
    ('ida_banco','Ida','Cadastrada'),('ida_kml','Ida','No KML'),('ida_modelo','Ida','No modelo'),
    ('volta_banco','Volta','Cadastrada'),('volta_kml','Volta','No KML'),('volta_modelo','Volta','No modelo'),
    ('sem_sentido_kml','Sem sentido identificado','KML'),('sem_sentido_modelo','Sem sentido identificado','Modelo'),
    ('sentidos','Conferência','Encontrados / cadastrados'),('situacao','Conferência','Identificação dos sentidos'),
    ('cadastro_fonte','Origem dos dados','Fontes cadastrais')]
REGISTRY_BOOL_COLUMNS = ['kml','modelo','ida_banco','ida_kml','ida_modelo','volta_banco','volta_kml','volta_modelo']


def consolidate_metadata(key, bank, active, features):
    """Prioriza cadastro; campos ausentes podem vir da lista de ativas ou das fontes."""
    candidates=[('Banco',[bank.get(key,{})]),('Lista de ativas',[active.get(key,{})]),
                ('KML',[f['properties'] for f in features if f['fonte']=='KML']),
                ('Modelo',[f['properties'] for f in features if f['fonte']=='MODELO'])]
    values,origins={},{}
    for field in METADATA_FIELDS:
        for source,items in candidates:
            options=list(dict.fromkeys(str(item[field]).strip() for item in items
                                       if item.get(field) is not None and str(item[field]).strip()))
            if options:
                values[field]=' / '.join(options)
                origins[field]=source
                break
    if 'situacao_cadastral' not in values and key in active:
        values['situacao_cadastral']='Ativa'
        origins['situacao_cadastral']='Lista de ativas'
    return values,origins


def build_inventory(active_lines, bank_lines, bank_directions, dataset):
    active = {r['linha_id']: r for r in active_lines if r.get('linha_id')}
    bank = {r['linha_id']: r for r in bank_lines if r.get('linha_id')}
    expected, grouped = defaultdict(set), defaultdict(list)
    for r in bank_directions:
        if r.get('linha_id') and r.get('linha_sentido'):
            expected[r['linha_id']].add(r['linha_sentido'])
    for r in dataset['rows']:
        if r['linha_id'] and r['fonte'] in SOURCES:
            grouped[r['linha_id']].append(r)
    records = []
    for key in sorted(set(active) | set(bank) | set(expected) | set(grouped)):
        features = grouped[key]
        observed = {f['linha_sentido'] for f in features if f['linha_sentido']}
        reference = expected[key]
        raw_senses = {f.get('raw_linha_sentido', f['linha_sentido']) for f in features
                      if f.get('raw_linha_sentido', f['linha_sentido'])}
        matched, missing, extra = observed & reference, reference - observed, raw_senses - reference
        source_senses = {source: sorted({f['linha_sentido'] for f in features
                         if f['fonte']==source and f['linha_sentido']}) for source in SOURCES}
        source_unidentified = {source: [dict(id=f['id'], raw_sense=f.get('raw_linha_sentido',''))
                               for f in features if f['fonte']==source and not f['linha_sentido']]
                               for source in SOURCES}
        status = ('no_reference' if not reference else 'complete' if not missing
                  else 'partial' if matched else 'none')
        metadata,metadata_sources = consolidate_metadata(key,bank,active,features)
        source_counts = {s: sum(f['fonte'] == s for f in features) for s in SOURCES}
        source_class = ('both' if all(source_counts.values()) else 'only_kml' if source_counts['KML']
                        else 'only_model' if source_counts['MODELO'] else 'none')
        name = metadata.get('nome') or ' → '.join(str(metadata[k]) for k in ('origem', 'destino') if metadata.get(k))
        records.append(dict(id=key, linha_id=key, nome=name or 'Nome não informado',
            metadata=metadata,metadata_sources=metadata_sources,
            active=key in active, in_bank=key in bank, found=bool(features),
            source_class=source_class, source_counts=source_counts,
            source_senses=source_senses, source_unidentified=source_unidentified,
            expected=sorted(reference), observed=sorted(observed), matched=sorted(matched),
            missing=sorted(missing), extra=sorted(extra), sense_status=status,
            feature_ids=[f['id'] for f in features],
            drawable_ids=[f['id'] for f in features if f['drawable']]))
    return records


def matches_sense_filter(record, value):
    """Usa o mesmo universo dos indicadores: cadastro e fonte por sentido exato."""
    expected = record['expected']
    key = record['linha_id']
    if value.startswith('bank_'):
        if not record['in_bank']:
            return False
        return {'bank_no_ida': key+'-I' not in expected,
                'bank_no_volta': key+'-V' not in expected,
                'bank_no_senses': not expected}[value]
    _, direction, category = value.split('_', 2)
    sense = key+'-'+direction
    if sense not in expected:
        return False
    kml = sense in record['source_senses']['KML']
    model = sense in record['source_senses']['MODELO']
    return {'only_kml': kml and not model, 'both': kml and model,
            'only_model': model and not kml, 'missing': not kml and not model}[category]


def filter_inventory(records, search='', active='all', source='all', bank='all', senses='all', found='all'):
    term = normalized_text(search).strip()
    result = []
    for r in records:
        if term and term not in normalized_text(' '.join([r['linha_id'], r['nome'], *r.get('metadata',{}).values(), *r['expected'], *r['observed']])):
            continue
        if active != 'all' and r['active'] != (active == 'yes'): continue
        if bank != 'all' and r['in_bank'] != (bank == 'yes'): continue
        if found != 'all' and r['found'] != (found == 'yes'): continue
        if source == 'kml' and not r['source_counts']['KML']: continue
        if source == 'model' and not r['source_counts']['MODELO']: continue
        if source in ('both', 'only_kml', 'only_model', 'none') and r['source_class'] != source: continue
        if senses in SENSE_FILTERS:
            if not matches_sense_filter(r, senses): continue
        elif senses == 'extra':
            if not r['extra']: continue
        elif senses != 'all' and r['sense_status'] != senses: continue
        result.append(r)
    return result


def summarize(records):
    active = sum(r['active'] for r in records)
    active_found = sum(r['active'] and r['found'] for r in records)
    return dict(total=len(records), active=active, active_found=active_found,
        active_missing=active-active_found, outside_found=sum(not r['active'] and r['found'] for r in records),
        found=sum(r['found'] for r in records), percent=active_found/active*100 if active else None,
        only_kml=sum(r['source_class']=='only_kml' for r in records),
        only_model=sum(r['source_class']=='only_model' for r in records),
        both=sum(r['source_class']=='both' for r in records),
        kml=sum(bool(r['source_counts']['KML']) for r in records),
        model=sum(bool(r['source_counts']['MODELO']) for r in records))


def summarize_bank_registration(records):
    """Lacunas do cadastro, por linha distinta do banco, sem consultar as fontes."""
    bank={r['linha_id'] for r in records if r['in_bank']}
    expected={key:set() for key in bank}
    for record in records:
        if record['linha_id'] in bank:
            expected[record['linha_id']].update(record['expected'])
    return dict(bank=len(bank),
        no_ida=sum(key+'-I' not in senses for key,senses in expected.items()),
        no_volta=sum(key+'-V' not in senses for key,senses in expected.items()),
        no_senses=sum(not senses for senses in expected.values()))


def summarize_directions(records):
    """Particiona os sentidos do banco por fonte, sem duplicar linhas ou feições."""
    result={}
    for direction in ('I','V'):
        expected={(r['linha_id'],r['linha_id']+'-'+direction) for r in records
                  if r['linha_id']+'-'+direction in r['expected']}
        sources={source:{(r['linha_id'],r['linha_id']+'-'+direction) for r in records
                         if r['linha_id']+'-'+direction in r['source_senses'][source]}
                 for source in SOURCES}
        kml,model=(sources[source] & expected for source in SOURCES)
        matched=kml | model
        result[direction]=dict(bank=len(expected),found=len(matched),missing=len(expected-matched),
            kml=len(kml),model=len(model),both=len(kml & model),
            only_kml=len(kml-model),only_model=len(model-kml),
            outside_bank=len((sources['KML'] | sources['MODELO'])-expected),
            percent=len(matched)/len(expected)*100 if expected else None)
    return result


def table_rows(records):
    result=[]
    for r in records:
        row=dict(id=r['id'], linha_id=r['linha_id'], nome=r['nome'],
        **{key:r.get('metadata',{}).get(key) or 'Não informado' for key in METADATA_FIELDS if key!='nome'},
        ativa='Presente' if r['active'] else 'Fora da lista',
        banco='Presente' if r['in_bank'] else 'Ausente',
        kml='Sim' if r['source_counts']['KML'] else 'Não',
        modelo='Sim' if r['source_counts']['MODELO'] else 'Não',
        sentidos=(f"{len(r['matched'])} de {len(r['expected'])}" if r['expected'] else 'Sem sentidos cadastrados no banco')
                 + (f" · +{len(r['extra'])} fora do banco" if r['extra'] and r['expected'] else ''),
        situacao=SENSE_LABELS[r['sense_status']], feicoes=len(r['feature_ids']),
        feicoes_kml=r['source_counts']['KML'],feicoes_modelo=r['source_counts']['MODELO'],
        sem_sentido_kml=len(r['source_unidentified']['KML']),sem_sentido_modelo=len(r['source_unidentified']['MODELO']),
        cadastro_fonte=' + '.join(dict.fromkeys(r.get('metadata_sources',{}).values())) or 'Não informado')
        for code,label in [('I','ida'),('V','volta')]:
            sense=r['linha_id']+'-'+code
            row[label+'_banco']='Sim' if sense in r['expected'] else 'Não'
            for source,field in [('KML','kml'),('MODELO','modelo')]:
                row[label+'_'+field]='Sim' if sense in r['source_senses'][source] else 'Não'
        result.append(row)
    return result


def map_payload(records, dataset):
    ids = {key for r in records for key in r['drawable_ids']}
    return dict(features=[dict(id=r['id'], geometry=dataset['collection']['features'][r['index']]['geometry'],
        linha_id=r['linha_id'], linha_sentido=r['linha_sentido'], fonte=r['fonte'], km=r['km'], operacao=r['operacao'],
        nome=r['properties'].get('nome',''),origem=r['properties'].get('origem',''),destino=r['properties'].get('destino',''),
        feicao=r['properties'].get('Name') or dataset['collection']['features'][r['index']].get('id') or r['id'])
        for r in dataset['rows'] if r['id'] in ids], colors=COLORS,
        fingerprint=dataset['fingerprint'], selectionMode='line')


def export_inventory(records, extra_fields=()):
    fields = [key for key,_,_ in REGISTRY_COLUMNS]+list(extra_fields)
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fields, delimiter=';', extrasaction='ignore')
    writer.writeheader()
    for row,record in zip(table_rows(records),records):
        row.update(record.get('registry_attributes',{}))
        # Prevent executable spreadsheet formulas in textual identifiers and names.
        writer.writerow({key: "'"+value if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@')) else value for key,value in row.items()})
    return '\ufeff' + output.getvalue()
