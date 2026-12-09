"""Padrão compartilhado para análise de linhas e feições de uma fonte."""
import json
from pathlib import Path
from dash import Dash, html, dcc, Input, Output, State, ctx, ClientsideFunction
from dash.exceptions import PreventUpdate
from .scene_layout import create_scene_layout
from .kml_cards import kml_layout, COUNTERS, SENSE_COUNTERS, FEATURE_SENSE_COUNTERS, ACTION_FILTERS, model_flow_style, active_chart_styles
from .scene_table import register_analysis_table, table_selection, export_table_rows
from .scene_callbacks import register_scene_callbacks
from .kml import dashboard_records, filter_inventory, summarize, drawing_table_rows, map_payload, export_analysis, export_geojson, ACTIVE_LABELS, DIRECTION_COLORS
from .charts import display_rows, yes_no_styles
from .kml_feature_table import register_feature_table, feature_line_rows
from .card_filters import register_card_selection, toggle_card_filters
from .column_filters import register_column_filters, filter_records, rule_summary
from .lazy_table import reference_ids
from .map_catalog import MapCatalog

ROOT=Path(__file__).resolve().parent.parent
FILTER_OPTIONS={
    'active':('Lista de ativas',[('all','Todas'),('yes','Na lista de ativas'),('no','Fora da lista')]),
    'indicated':('Sentido no KML',[('all','Todos'),('yes','Informado na origem'),('no','Não informado')]),
    'identified':('Sentido identificado',[('all','Todos'),('yes','Identificado no banco'),('no','Ainda não identificado')]),
    'bank':('Cadastro no banco',[('all','Todas'),('yes','Presentes no banco'),('no','Ausentes no banco'),('unknown','Sem referência')]),
    'sense':('Linhas por sentido',[('all','Todas'),('only_I','Só ida'),('only_V','Só volta'),('both','Ida e volta'),('none','Sem sentido identificado')]),
    'feature_sense':('Feições por sentido',[('all','Todas'),('only_I','Só ida'),('only_V','Só volta'),('none','Sem sentido identificado')]),
    'match':('Presença no modelo',[('all','Todas'),('only_kml','Somente no KML'),('both','Também no modelo')]),
}
FILTER_KEYS=list(FILTER_OPTIONS)
CARDS=['metric-features','metric-lines']
QUICK=[key for key in ACTION_FILTERS if key not in CARDS]
COMPARISON_BARS={'kml-active':'active','kml-outside':'outside','kml-bank':'bank','kml-no-bank':'outside_bank'}


def percentage(value,total):
    return (f'{value / total * 100:.1f}'.replace('.',',')+'%') if total else '—'


def create_source_app(server, records, *, page='kml', record_loader=None, dataset_token=None, data_controls=(), demo=True):
    source_label='modelo' if page=='model' else 'KML'
    source_name=source_label.upper()
    peer_label='KML' if page=='model' else 'modelo'
    base_path='/modelo/' if page=='model' else '/kml/'
    export_id='export-model-geo' if page=='model' else 'export-kml-geo'
    combined=page=='routes'
    if combined:
        source_label='KML e modelo';source_name='TOTAL';base_path='/rotas/';export_id='export-totals-geo'
    page_title='Rotas totais' if combined else 'Análise do modelo' if page=='model' else 'Análise de KML'
    records=dashboard_records(records)
    raw_attributes=any(r.get('raw_attributes') for r in records)
    from .real_data import attribute_columns, attribute_rows, export_attributes
    raw_columns=attribute_columns(records) if raw_attributes else []
    def current(token=None):
        return record_loader(token) if record_loader else records
    data_inputs=[Input('dataset','data')] if record_loader else []
    data_states=[State('dataset','data')] if record_loader else []
    counters=dict(COUNTERS);actions=dict(ACTION_FILTERS)
    if combined:
        counters['kml-only-model']='only_model'
        actions['kml-only-model']=('match','only_model')
    quick=[key for key in actions if key not in CARDS]
    options=dict(FILTER_OPTIONS)
    if raw_attributes:
        options['identified']=('Sentido identificado',[('all','Todos'),('yes','Com linha_sentido informado'),('no','Sem dado de sentido')])
    options['indicated']=(f'Sentido no {source_label}',FILTER_OPTIONS['indicated'][1])
    options['match']=(f'Presença no {peer_label}',[('all','Todas'),('only_kml',f'Somente no {source_label}'),('both',f'Também no {peer_label}')])
    if combined:
        options['indicated']=('Sentido na origem',FILTER_OPTIONS['indicated'][1])
        options['match']=('Linhas por fonte',[('all','Todas'),('only_kml','Só KML'),('both','KML e modelo'),('only_model','Só modelo')])
        options['source']=('Fonte da feição',[('all','Todas'),('KML','KML'),('MODELO','Modelo')])
    if page in ('model','routes'):
        options['operation']=('Operação',[('all','Todas'),*[(op,op) for op in sorted({r['operacao'] for r in records})]])
    filter_keys=list(options)
    lookup={r['id']:r for r in records}
    initial_map=map_payload(records,source_name=source_name)
    direction_colors=initial_map['colors']
    app=Dash(__name__,server=server,url_base_pathname=base_path,assets_folder=str(ROOT/'assets'),
        assets_ignore=r'(01-maplibre\.js|02-deck\.js|maplibre\.css)',external_scripts=['/assets/vendor/01-maplibre.js'],
        external_stylesheets=['/assets/vendor/maplibre.css'],title='ROTAS | '+page_title,update_title=None,
        meta_tags=[{'name':'viewport','content':'width=device-width, initial-scale=1'}])
    catalog=MapCatalog(app)
    app._map_catalog=catalog
    catalog.publish(initial_map,dataset_token or 'static')
    def map_entry(token=None):
        version=token if record_loader else 'static'
        return catalog.get_or_publish(version,lambda:map_payload(current(token),source_name=source_name))
    app.layout=create_scene_layout(options,page=page,title=page_title,
        data_badge=None if demo else html.Span('Dados reais',className='scene-demo',title='Dados fornecidos em DADOS_DASHBOARD.zip · 02/11/2026'),section_title='Feições e rotas',
        metrics=[(f'Feições do {source_label}','metric-features','Todas as feições deste recorte'),('Linhas distintas','metric-lines','Sem repetir linha_id')],
        overview=[],detail_title='Resumo da feição',table_title=f'Feições do {source_label}',
        table_note=f'Uma linha por feição do {source_label}. Feições repetidas para uma linha são preservadas. “Fora da lista” não significa necessariamente inativa.',
        columns=raw_columns if raw_attributes else [('feicao','Feição'),('linha_id','Linha')]+([('fonte','Fonte')] if combined else [])+[('nome','Trajeto'),('ativa','Lista de ativas'),('banco','Banco'),
                 ('indicado','Sentido na origem' if combined else f'Sentido no {source_label}'),('identificado','Identificado no banco'),('linha_sentido','Linha e sentido'),(('operacao','Operação') if page in ('model','routes') else ('arquivo','Arquivo KML'))]+([('arquivo','Arquivo de origem')] if combined else []),
        legend=direction_colors,search_label=f'Buscar no {source_label}',search_placeholder='Buscar linha, feição ou trajeto' if page=='model' else 'Buscar linha, feição ou arquivo',
        map_settings=[html.Div([html.Label('Sentidos no mapa'),dcc.Checklist(
                id='kml-visible-directions',value=list(direction_colors),
                options=[{'label':html.Span([html.I(style={'background':color}),label]),'value':label}
                         for label,color in direction_colors.items()],
                className='map-direction-toggles',labelStyle={'display':'flex'})],
                className='map-direction-settings',title='Ligue ou desligue cada sentido no mapa. Os totais dos cards não mudam.'),*data_controls],
        extra_exports=[html.Button(f'GeoJSON {source_label}',id=export_id,className='button quiet')])
    if record_loader: app.layout.children.insert(0,dcc.Store(id='dataset',data=dataset_token))
    app.layout=kml_layout(app.layout,source_label,peer_label,page)
    def table_values(rows):
        return attribute_rows(rows) if raw_attributes else display_rows(drawing_table_rows(rows),['identificado'])
    def load_table(ids,version):
        available={r['id']:r for r in current(version if record_loader else None)}
        return table_values([available[key] for key in ids if key in available])
    table_repository=register_analysis_table(app,load_table,('export-lines',export_id))
    app._table_full_reference=lambda token=None:table_repository.describe(
        [r['id'] for r in current(token or dataset_token)],token or dataset_token or 'static')
    register_column_filters(app,table_values(records))
    def apply_columns(rows,rules):
        if not rules: return rows
        return filter_records(rows,rules,{row['id']:row for row in table_values(rows)})
    filter_inputs=[Input('line-search','value')]+[Input('line-'+key,'value') for key in filter_keys]
    filter_states=[State('line-search','value')]+[State('line-'+key,'value') for key in filter_keys]
    register_feature_table(app,records,filter_keys,filter_inputs,record_loader,data_inputs,column_filter=apply_columns)
    register_card_selection(app, {key:{pair[0]:pair[1]} if pair and pair[1]!='all' else {}
                                 for key,pair in actions.items()})

    @app.callback(Output('dock-legend','children'),Input('kml-visible-directions','value'))
    def map_legend(visible):
        return [html.Span([html.I(style={'background':color}),label],
                className='' if label in (visible or []) else 'legend-muted',
                title=label+(' visível' if label in (visible or []) else ' oculto')+' · Ajuste em Controles do mapa')
                for label,color in direction_colors.items()]

    @app.callback(Output('line-search','value'),*[Output('line-'+key,'value') for key in filter_keys],
        *data_inputs,Input('line-reset','n_clicks'),Input('column-clear','n_clicks'),*[Input(key,'n_clicks') for key in CARDS+quick],*filter_states,prevent_initial_call=True)
    def quick_filter(*args):
        if not ctx.triggered[0].get('value'): raise PreventUpdate
        values=list(args[-(len(filter_keys)+1):]);trigger=ctx.triggered_id
        if trigger in ('dataset','line-reset','column-clear','metric-features'): return '',*['all']*len(filter_keys)
        if trigger not in actions: raise PreventUpdate
        # The total removes the source comparison; other cards toggle their rule.
        if trigger=='metric-lines':
            values[filter_keys.index('match')+1]='all'
            return values
        applied=dict(zip(['search',*filter_keys],values))
        updated=toggle_card_filters(applied,app._card_filter_conditions.get(trigger,{}))
        return [updated[field] for field in ['search',*filter_keys]]

    @app.callback(Output('map-data','data'),Output('line-table-source','data'),
        *[Output(key+'-value','children') for key in counters],
        *[Output(key+'-percent','children') for key in SENSE_COUNTERS],
        *[Output(key+'-percent','children') for key in FEATURE_SENSE_COUNTERS],
        *[Output(key+'-bar','style') for key in ('kml-active','kml-outside')],
        *[Output(key+'-fill','style') for key in ('kml-bank','kml-no-bank')],
        *[Output(key+'-percent','children') for key in COMPARISON_BARS],
        *[Output(key+'-bar','disabled') for key in COMPARISON_BARS],
        Output('kml-model-flow','style'),Output('kml-model-percent','children'),Output('kml-only-percent','children'),Output('kml-bank-reference','children'),
        Output('map-count','children'),Output('line-table-caption','children'),Output('line-empty','children'),
        Output('filter-summary','children'),Output('table-count','children'),Output('kml-active-side-percent','children'),
        *([Output('kml-only-model-percent','children')] if combined else []),
        *filter_inputs,Input('kml-visible-directions','value'),Input('column-filters','data'),*data_inputs)
    def update_view(search,*values):
        token=values[-1] if record_loader else None
        available=current(token)
        if record_loader: values=values[:-1]
        filters=dict(zip(filter_keys,values[:-2]));visible_directions=values[-2];column_rules=values[-1]
        rows=apply_columns(filter_inventory(available,search,**filters),column_rules);s=summarize(rows)
        payload=map_entry(token).recut([r['id'] for r in rows],visible_directions=visible_directions or [],
            emptyMessage='Nenhuma feição visível. Confira os sentidos ligados na legenda e os filtros.')
        labels=[options[key][0]+': '+dict(options[key][1]).get(value,value) for key,value in filters.items() if value!='all']
        if search: labels.insert(0,'Busca: '+search)
        reference=f'{s["unknown_bank"]} linha(s) sem referência de cadastro.' if s['unknown_bank'] else ''
        return (payload,table_repository.describe([r['id'] for r in rows],token or 'static'),
            *[str(s[key]) for key in counters.values()],
            *[percentage(s[key],s['lines']) for key in SENSE_COUNTERS.values()],
            *[percentage(s[key],s['total']) for key in FEATURE_SENSE_COUNTERS.values()],
            *active_chart_styles(s),
            *[{'width':f'{s[key]/max(1,s["lines"])*100:.5f}%'} for key in ('bank','outside_bank')],
            *[percentage(s[key],s['lines']) for key in COMPARISON_BARS.values()],
            *[s[key]==0 and filters[ACTION_FILTERS[control][0]]!=ACTION_FILTERS[control][1]
              for control,key in COMPARISON_BARS.items()],
            model_flow_style(s,combined),percentage(s['both'],s['lines']),percentage(s['only_kml'],s['lines']),reference,
            f'{payload["featureCount"]} feições',
            f'{len(rows)} feições · {s["lines"]} linhas distintas · Clique em Linha ID para abrir no mapa.',
            '' if rows else 'Nenhuma feição corresponde aos filtros. Use “Limpar” para voltar ao conjunto completo.',
            f'{s["lines"]} linhas distintas · {len(rows)} de {len(available)} feições'+(' · '+' · '.join(labels) if labels else f' · Todas as feições do {source_label}')+rule_summary(column_rules),
            str(len(rows)),percentage(s['active'],s['lines']),*([percentage(s['only_model'],s['lines'])] if combined else []))

    @app.callback(Output('selected','data'),Input('map-click','data'),Input('line-table','active_cell'),Input('line-table','data'),Input('close-detail','n_clicks'),Input('kml-visible-directions','value'),Input('line-table-source','data'),State('selected','data'),*data_states)
    def select_feature(event,cell,rows,close,visible_directions,reference,selected,*tokens):
        records=current(tokens[0] if tokens else None);lookup={r['id']:r for r in records}
        global_ids=set(reference_ids(reference))
        if ctx.triggered_id=='line-table-source':
            if isinstance(selected,dict):
                if not any(r['id'] in global_ids and r['linha_id']==selected.get('linha_id') for r in records):return None
            elif selected is not None and selected not in global_ids:return None
            raise PreventUpdate
        if ctx.triggered_id=='kml-visible-directions':
            selection=[r for r in records if r['linha_id']==selected.get('linha_id')] if isinstance(selected,dict) else [lookup[selected]] if selected in lookup else []
            if selection and not map_payload(selection,visible_directions=visible_directions or [])['features']:
                return None
            raise PreventUpdate
        if ctx.triggered_id=='map-click' and event and event.get('line_id'):
            line=event['line_id']
            if any(r['linha_id']==line and r['id'] in global_ids for r in records):
                return {'kind':'line','linha_id':line}
            raise PreventUpdate
        if ctx.triggered[0]['prop_id']=='line-table.data' and isinstance(selected,dict):
            if not any(r['linha_id']==selected.get('linha_id') for r in (rows or [])): return None
            raise PreventUpdate
        return table_selection(event,cell,rows,selected,columns=('linha_id',) if raw_attributes else ('linha_id','feicao'),global_ids=global_ids)

    @app.callback(Output('line-detail','children'),Output('line-inspection','style'),Output('line-map-layout','className'),
        Output('line-table','style_data_conditional'),Output('expand-map','children'),Output('expand-map','aria-expanded'),Output('line-overview','style'),Output('kml-detail-title','children'),
        Input('selected','data'),Input('expand-map','n_clicks'),*data_inputs)
    def detail(selected,clicks,*tokens):
        records=current(tokens[0] if tokens else None);lookup={r['id']:r for r in records}
        line=selected.get('linha_id') if isinstance(selected,dict) and selected.get('kind')=='line' else None
        line_records=[r for r in records if r['linha_id']==line] if line else []
        r=lookup.get(selected) if isinstance(selected,str) else None;expanded=bool((clicks or 0)%2)
        layout=f'shell lines-page map-scene {page}-page analysis-layout kml-lines-layout restored-layout sidenav-layout'+(' has-selection' if r or line_records else '')+(' is-expanded' if expanded else '')
        styles=[{'if':{'state':'active'},'backgroundColor':'rgba(30,104,159,.32)','border':'1px solid #47c8e5'},
                *yes_no_styles(['identificado'])]
        toggle='Mostrar painéis' if expanded else 'Ocultar painéis'
        if line_records:
            first=line_records[0];counts=feature_line_rows(line_records)[0]
            styles.append({'if':{'filter_query':'{linha_id} = '+json.dumps(line)},'backgroundColor':'rgba(30,104,159,.32)'})
            content=[html.Span('Linha selecionada',className='muted'),html.H3(line,className='selected-title'),
                html.P(first['nome'],className='route-name'),
                html.Div([html.Span(ACTIVE_LABELS[first['active_state']],className='detail-chip')],className='detail-chips'),
                html.Dl([html.Div([html.Dt(label),html.Dd(value)]) for label,value in [
                    ('Cadastro no banco',{'yes':'Presente','no':'Ausente','unknown':'Sem referência'}.get(first.get('bank_state'),'Sem referência')),
                    (f'Feições no {source_label}',str(counts['all'])),('Ida',str(counts['I'])),('Volta',str(counts['V'])),
                    ('Sem sentido identificado',str(counts['none']))]])]
            return content,{},layout,styles,toggle,str(not expanded).lower(),{'display':'none'},'Resumo da linha'
        if not r: return [],{'display':'none'},layout,styles,toggle,str(not expanded).lower(),{},'Resumo da feição'
        styles.append({'if':{'filter_query':'{id} = '+json.dumps(selected)},'backgroundColor':'rgba(30,104,159,.32)'})
        content=[html.Span('Feição selecionada',className='muted'),html.H3(r.get('feicao',r['id']),className='selected-title'),html.P(r['nome'],className='route-name'),
            html.Div([html.Span(ACTIVE_LABELS[r['active_state']],className='detail-chip')],className='detail-chips'),
            html.Dl([html.Div([html.Dt(label),html.Dd(value)]) for label,value in [
                ('Linha',r['linha_id'] or 'Não identificada'),('Cadastro no banco',{'yes':'Presente','no':'Ausente','unknown':'Sem referência'}.get(r.get('bank_state'),'Sem referência')),(('Fonte',r['fonte']) if combined else ('Operação',r.get('operacao','Não informada')) if page=='model' else (('Nome da feição',r['original']['properties'].get('Name','')) if raw_attributes else ('Arquivo KML',r['arquivo']))),
                (f'Sentido informado no {source_label}',r['sentido_origem'] or 'Não informado'),
                ('Cor no mapa',map_payload([r])['features'][0]['colorKey']),
                ('Sentido identificado' if raw_attributes else 'Sentido identificado no banco',(r['original']['properties'].get('linha_sentido') or 'Dado não recebido') if raw_attributes else (r['linha_sentido'] or 'Ainda não identificado'))]])]
        return content,{},layout,styles,toggle,str(not expanded).lower(),{'display':'none'},'Resumo da feição'

    register_scene_callbacks(app)

    @app.callback(Output('line-download','data'),Input('export-lines','n_clicks'),Input(export_id,'n_clicks'),State('line-table','derived_virtual_row_ids'),
        State('line-table','data'),State('line-table','derived_filter_query_structure'),State('line-table','filter_query'),State('line-table','selected_row_ids'),
        *filter_states,State('column-filters','data'),*data_states,prevent_initial_call=True)
    def download(csv_click,geo_click,table_ids,loaded_rows,expression,query,checked_ids,*filters):
        if not any([csv_click,geo_click]): raise PreventUpdate
        tokens=filters[-1:] if record_loader else ()
        available=current(tokens[0] if tokens else None)
        if record_loader: filters=filters[:-1]
        rows=export_table_rows(apply_columns(filter_inventory(available,filters[0],**dict(zip(filter_keys,filters[1:-1]))),filters[-1]),
            table_ids,loaded_rows,table_values,expression,query or '',checked_ids)
        is_demo=app._repository.get(tokens[0])['demo'] if combined else demo
        prefix='DEMONSTRACAO_' if is_demo else ''
        if ctx.triggered_id=='export-lines':
            content=export_attributes(rows,[k for k,_ in raw_columns]) if raw_attributes else export_analysis(rows,source_name)
            return dict(content=content,filename='rotas_totais_feicoes.csv' if combined else f'{prefix}{source_label.lower()}_feicoes.csv',type='text/csv;charset=utf-8')
        return dict(content=export_geojson(rows,demo=is_demo),filename='rotas_totais.geojson' if combined else f'{prefix}rotas_{source_label.lower()}.geojson',type='application/geo+json')

    app.clientside_callback(ClientsideFunction(namespace='rota',function_name='render'),Output('map-result','data'),Input('map-data','data'),Input('selected','data'),Input('elevation','value'),Input('layers','value'),Input('fit-map','n_clicks'),Input('toggle-3d','n_clicks'),Input('map-theme','value'))
    app.clientside_callback(ClientsideFunction(namespace='rota',function_name='sceneChanged'),Output('scene-result','data'),Input('line-map-layout','className'))
    app._filter_keys=filter_keys
    app._feature_records=records
    app._source_name=source_name
    return app
