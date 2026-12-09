"""Rotas totais: o padrão KML/Modelo aplicado à união das duas fontes."""
import base64
from functools import lru_cache
from copy import deepcopy
from dash import html, dcc, Input, Output, State, ctx, no_update
from dash.exceptions import PreventUpdate
from .data import DataError, load_upload
from .source_page import create_source_app, FILTER_KEYS as SOURCE_FILTER_KEYS, CARDS, QUICK as SOURCE_QUICK
from .kml import dashboard_records
from .totals import build_inventory
from .totals_demo import demo_totals_dataset

FILTER_KEYS=[*SOURCE_FILTER_KEYS,'source','operation']
QUICK=[*SOURCE_QUICK,'kml-only-model']


def analysis_features(dataset):
    """Use as associações preparadas sem deduplicar desenhos ou inferir cadastro."""
    reference=dataset.get('totals_reference',{})
    bank=reference.get('bank_lines')
    bank=set(bank) if bank is not None else None
    records=[]
    for row in build_inventory(dataset):
        source=row['fonte'].strip().upper()
        if source not in ('KML','MODELO'): continue
        original=deepcopy(dataset['collection']['features'][row['index']])
        line=row['linha_id'];sense=row['linha_sentido']
        senses=[s for s in (line+'-I',line+'-V') if s==sense]
        raw=row['properties'].get('sentido_origem') or row['properties'].get('sentido') or ''
        records.append(dict(
            id=row['id'],feicao=row['feicao'],linha_id=line,nome=row['nome'],fonte=source,
            arquivo=row['properties'].get('arquivo',''),operacao=row['operacao'],
            active_state=row['active_state'],bank_state='unknown' if bank is None else 'yes' if line in bank else 'no',
            match=row['presence'],indicated=bool(raw),sentido_origem=str(raw),
            identified=bool(senses),linha_sentido=sense if senses else '',linhas_sentido=senses,
            original=original,route=None,route_status='absent',reason='',drawable=row['drawable']))
    if dataset.get('raw_attributes'):
        for record in records:
            record['raw_attributes']=True
            record['original_file']=dataset['original_files'][record['id']]
    records=dashboard_records(records)
    # Classifique usando somente as fontes que efetivamente têm traçados na aba.
    sources={}
    for record in records: sources.setdefault(record['linha_id'],set()).add(record['fonte'])
    for record in records:
        found=sources[record['linha_id']]
        record['match']='both' if len(found)==2 else 'only_kml' if found=={'KML'} else 'only_model'
    return records


def create_totals_app(repo,startup_error='',server=True,demo_factory=None):
    @lru_cache(maxsize=9)
    def records(token):
        try: return analysis_features(repo.get(token))
        except DataError: return []
    controls=[html.Details([
        html.Summary('Dados e importação'),
        html.P(id='totals-dataset-name',className='muted'),
        dcc.Upload(id='upload',children=html.Button('Importar pacote',className='button quiet'),
                   accept='.zip,.geojson,.json',multiple=False,max_size=100*1024*1024),
        html.Button('Ver demonstração',id='demo',className='text-button'),
        html.P(startup_error,id='import-message',role='status',className='muted'),
    ],className='totals-data-tools')]
    real=repo.get(repo.initial).get('real_data',False)
    if real:
        controls=[html.P(repo.get(repo.initial)['name'],className='muted')]
    app=create_source_app(server,records(repo.initial),page='routes',record_loader=records,
                          dataset_token=repo.initial,data_controls=controls,demo=repo.get(repo.initial)['demo'])
    app.server.config['MAX_CONTENT_LENGTH']=145*1024*1024

    if not real:
        @app.callback(Output('dataset','data'),Output('import-message','children'),
            Input('upload','contents'),Input('demo','n_clicks'),State('upload','filename'),prevent_initial_call=True)
        def import_data(contents,clicks,filename):
            try:
                if ctx.triggered_id=='demo':
                    return repo.put((demo_factory or demo_totals_dataset)()),'Demonstração consolidada ativada.'
                if not contents: raise PreventUpdate
                _,encoded=contents.split(',',1)
                dataset=load_upload(base64.b64decode(encoded,validate=True),filename or '')
                return repo.put(dataset),'Importado: '+(filename or 'pacote')+'. A base original foi preservada.'
            except (DataError,ValueError,TypeError) as exc:
                return no_update,'Não foi possível importar: '+str(exc)

        @app.callback(Output('line-operation','options'),Output('totals-dataset-name','children'),Input('dataset','data'))
        def options(token):
            try:
                dataset=repo.get(token)
                return [{'label':'Todas','value':'all'}]+[{'label':op or 'Não informada','value':op}
                    for op in sorted({r['operacao'] for r in records(token)})],dataset['name']
            except DataError: return [{'label':'Todas','value':'all'}],'Sem dados'

    app._repository=repo
    return app
