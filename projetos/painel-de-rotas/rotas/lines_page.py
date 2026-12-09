"""Análise de linhas: mapa integral, painéis laterais e tabela recolhível."""
import json
from pathlib import Path
from dash import Dash, html, dcc, dash_table, Input, Output, State, ctx, ClientsideFunction, ALL, no_update
from dash.exceptions import PreventUpdate
from .scene_layout import create_scene_layout
from .central_layout import floating_layout, line_detail
from .scene_callbacks import register_scene_callbacks
from .lines_demo import demo_line_inventory
from .lines import filter_inventory, summarize, summarize_directions, summarize_bank_registration, table_rows, map_payload, export_inventory, SENSE_LABELS, SENSE_FILTERS, COLORS, REGISTRY_COLUMNS, REGISTRY_BOOL_COLUMNS
from .charts import panel, presence_matrix, display_rows, yes_no_styles
from .table_filters import filter_table_rows
from .card_filters import register_card_selection, toggle_card_filters
from .column_filters import register_column_filters, filter_records, rule_summary
from .performance import install_response_compression
from .lazy_table import TableDataRepository, reference_ids, reference_count
from .scene_table import export_table_rows
from .map_catalog import MapCatalog

ROOT = Path(__file__).resolve().parent.parent
FILTER_OPTIONS = {
    'active': ('Lista de ativas', [('all','Todas'),('yes','Presentes na lista'),('no','Fora da lista')]),
    'source': ('Onde a linha aparece', [('all','Todas'),('kml','No KML, incluindo ambas'),('model','No modelo, incluindo ambas'),('only_kml','Apenas no KML'),('only_model','Apenas no modelo'),('both','No KML e no modelo'),('none','Sem KML nem modelo')]),
    'bank': ('Cadastro no banco', [('all','Todas'),('yes','Presentes no banco'),('no','Ausentes do banco')]),
    'senses': ('Identificação dos sentidos', [('all','Todos'),*SENSE_LABELS.items(),('extra','Encontrados fora do banco'),*SENSE_FILTERS.items()]),
    'found': ('Registro no KML ou no modelo', [('all','Todas'),('yes','Com registro'),('no','Sem registro')]),
}
FILTER_KEYS = list(FILTER_OPTIONS)
CARD_IDS = ['metric-active','metric-found','metric-missing','metric-outside']
SOURCE_FILTERS = {'source-total':'all','source-kml':'kml','source-model':'model','source-both':'both',
                  'source-only-kml':'only_kml','source-only-model':'only_model'}
SOURCE_IDS = list(SOURCE_FILTERS)


def number(value):
    return f'{value:,}'.replace(',','.')


def direction_summary(direction, label, status, selected='all'):
    total=status['bank']
    percent=lambda value: 100*value/total if total else 0
    segments=[('only_kml','Só KML'),('both','KML e modelo'),
              ('only_model','Só modelo'),('missing','Sentido ainda não encontrado')]
    bar_label='; '.join(f'{name}: {status[key]}' for key,name in segments)
    coverage=f"{status['percent']:.1f}".replace('.',',')+'%' if total else 'Sem cadastro'
    content=[
        html.Div([html.H3(label),html.Div([
            html.Strong(f"{number(status['found'])} de {number(total)}"),
            html.Span(' · '+coverage)],className='direction-coverage')],className='direction-heading'),
        html.Div([
            html.Button(number(status[key]) if percent(status[key])>=7 else '',
                id={'type':'sense-filter','value':f'coverage_{direction}_{key}'},
                type='button', n_clicks=0,
                className='card-filter-control direction-segment direction-segment--'+key,
                style={'width':f'{percent(status[key]):.5f}%'},title=f'{label} · {name}: {number(status[key])}. Clique para filtrar; clique novamente para limpar.',
                **{'aria-label':f'Filtrar {label.lower()} · {name}: {number(status[key])}',
                   'aria-pressed':str(selected==f'coverage_{direction}_{key}').lower(),
                   'data-category':key,'data-count':str(status[key])})
            for key,name in segments if status[key]
        ] if total else html.Span('Nenhum sentido cadastrado neste filtro',className='direction-empty'),
            className='direction-stack',role='group',**{'aria-label':label+' — '+bar_label if total else label+': nenhum sentido cadastrado neste filtro'})]
    if total:
        content.append(html.Div([
            html.Div([
                html.I(style={'left':f'{percent(offset):.5f}%','width':f'{percent(status[key]):.5f}%'},**{'aria-hidden':'true'}),
                html.Span(f'{name} {number(status[key])}',style={'left':f'min({percent(offset):.5f}%, calc(100% - 85px))'})
            ],className='direction-source-range direction-source-range--'+key)
            for key,name,offset in [('kml','KML',0),('model','Modelo',status['only_kml'])]
        ],className='direction-source-ranges'))
    content.append(html.Div([
        html.Div([html.Strong(number(status[key])),html.Span(name)],className='direction-count direction-count--'+key)
        for key,name in [('bank','No banco'),('kml','No KML'),('model','No modelo'),('missing','Faltam')]
    ],className='direction-counts'))
    if status['outside_bank']:
        quantity=status['outside_bank']
        content.append(html.P(f"+{number(quantity)} {'linha' if quantity==1 else 'linhas'} com {label.lower()} encontrada, sem esse sentido cadastrado no banco.",
            className='direction-outside'))
    return html.Section(content,className='direction-summary',
        **{'data-direction':direction,**{'data-'+key.replace('_','-'):str(value)
           for key,value in status.items() if key!='percent'}})


def create_lines_app(server, inventory=None):
    records, dataset = inventory if inventory is not None else demo_line_inventory()
    registry_columns=[*REGISTRY_COLUMNS,*[(k,'Cadastro',k) for k in dataset.get('registry_extra_fields',[])]]
    lookup = {r['id']:r for r in records}
    feature_lookup = {f['id']:f['linha_id'] for f in dataset['rows']}
    app = Dash(__name__,server=server,url_base_pathname='/',assets_folder=str(ROOT/'assets'),
        assets_ignore=r'(01-maplibre\.js|02-deck\.js|maplibre\.css)',external_scripts=['/assets/vendor/01-maplibre.js'],
        external_stylesheets=['/assets/vendor/maplibre.css'],title='ROTAS | Análise de linhas',update_title=None,
        meta_tags=[{'name':'viewport','content':'width=device-width, initial-scale=1'}])
    install_response_compression(app.server)
    catalog=MapCatalog(app)
    app._map_catalog=catalog
    map_entry=catalog.publish(map_payload(records,dataset),dataset['fingerprint'])
    numeric_columns={'feicoes','feicoes_kml','feicoes_modelo','sem_sentido_kml','sem_sentido_modelo'}
    column_labels={'ida_banco':'Ida no banco','ida_kml':'Ida no KML','ida_modelo':'Ida no modelo',
                   'volta_banco':'Volta no banco','volta_kml':'Volta no KML','volta_modelo':'Volta no modelo',
                   'sem_sentido_kml':'KML sem sentido','sem_sentido_modelo':'Modelo sem sentido'}
    widths={'linha_id':100,'nome':240,'origem':145,'destino':145,'operadora':225,'itinerario':285,
            'situacao':225,'sentidos':150,'cadastro_fonte':180,'ativa':108,'situacao_cadastral':112,
            'banco':96,'cd_ibge_origem':108,'cd_ibge_destino':108,'operacao':108,
            **{key:88 for key in numeric_columns|set(REGISTRY_BOOL_COLUMNS)},
            'sem_sentido_kml':108,'sem_sentido_modelo':108}
    app.layout = create_scene_layout(FILTER_OPTIONS,
        data_badge=None if dataset['demo'] else html.Span('Dados reais',className='scene-demo',title=dataset['name']),
        table_title='Tabela geral de linhas',
        table_note=None,
        search_placeholder='Buscar linha, cidade ou operadora',
        table_options=dict(
            columns=[{'id':key,'name':column_labels.get(key,label),'type':'numeric' if key in numeric_columns else 'text'} for key,group,label in registry_columns],
            filter_action='custom', filter_query='',
            filter_options={'case':'insensitive','placeholder_text':'Filtrar…'},
            style_filter={'backgroundColor':'#0d2434','color':'#d4e9f7','borderBottom':'1px solid #396078','padding':'6px'},
            tooltip_duration=None,
            style_table={'overflowX':'auto','overflowY':'auto','width':'100%','height':'auto','maxHeight':'none'},
            style_cell={'backgroundColor':'#102332','color':'#d4e1e9','border':'none','borderBottom':'1px solid rgba(69,135,189,.15)',
                'padding':'8px 10px','fontFamily':'Barlow, Helvetica Neue, Arial, sans-serif','fontSize':14,'textAlign':'left',
                'width':108,'minWidth':108,'maxWidth':108,'whiteSpace':'nowrap','overflow':'hidden','textOverflow':'ellipsis'},
            style_header={'backgroundColor':'#163449','color':'#c0dcec','fontWeight':'500','fontSize':13,'borderBottom':'1px solid #315269'},
            style_cell_conditional=[{'if':{'column_id':key},'width':width,'minWidth':width,'maxWidth':width} for key,width in widths.items()]+
                [{'if':{'column_id':key},'textAlign':'center'} for key in numeric_columns|set(REGISTRY_BOOL_COLUMNS)]+
                [{'if':{'column_id':'linha_id'},'fontWeight':600,'color':'#8dd3ff','fontFamily':'IBM Plex Mono, ui-monospace, monospace','fontSize':13}]))

    app.layout = floating_layout(app.layout)
    registry_values=table_rows(records)
    for item,record in zip(registry_values,records): item.update(record.get('registry_attributes',{}))
    column_values={r['id']:r for r in display_rows(registry_values,REGISTRY_BOOL_COLUMNS)}
    table_repository=TableDataRepository(lambda ids,version:[column_values[key] for key in ids if key in column_values])
    app._table_repository=table_repository
    app._table_full_reference=lambda token=None:table_repository.describe([r['id'] for r in records])
    register_column_filters(app,list(column_values.values()))
    def current_rows(search,active,source,bank,senses,found,column_rules=None):
        return filter_records(filter_inventory(records,search,active,source,bank,senses,found),column_rules,column_values)
    app.layout.children.append(dcc.Store(id='line-table-source',data=[]))
    from .central_layout import find
    drawer = find(app.layout,id='table-drawer')
    drawer.children.insert(1,html.Div([
        html.Div([
            html.Strong('Filtrar por coluna'),
            html.Span('Digite para conter · = igual · != diferente · > maior · < menor',className='column-filter-help'),
            html.Span(id='table-filter-count',role='status'),
        ],className='table-filter-description'),
        html.Button('Limpar filtros da tabela',id='table-clear-filters',className='button quiet',type='button'),
    ],className='table-filter-toolbar'))

    filter_inputs = [Input('line-search','value')]+[Input('line-'+key,'value') for key in FILTER_KEYS]
    filter_states = [State('line-search','value')]+[State('line-'+key,'value') for key in FILTER_KEYS]
    register_card_selection(app, {
        'metric-active':{'active':'yes','source':'all','found':'all'},
        'metric-found':{'active':'yes','source':'all','found':'yes'},
        'metric-missing':{'active':'yes','source':'all','found':'no'},
        'metric-outside':{'active':'no','source':'all','found':'yes'},
        'source-total':{'source':'all','found':'yes'},
        **{key:{'source':value,'found':'all'} for key,value in SOURCE_FILTERS.items() if key!='source-total'},
    })

    @app.callback(Output('line-search','value'),*[Output('line-'+key,'value') for key in FILTER_KEYS],
        Input('line-reset','n_clicks'),Input('column-clear','n_clicks'),*[Input(key,'n_clicks') for key in CARD_IDS+SOURCE_IDS],*filter_states,prevent_initial_call=True)
    def quick_filter(*args):
        values=list(args[-6:]); trigger=ctx.triggered_id
        if trigger in ('line-reset','column-clear'): return ('',*['all']*5)
        applied=dict(zip(['search',*FILTER_KEYS],values))
        updated=toggle_card_filters(applied,app._card_filter_conditions.get(trigger,{}))
        return [updated[field] for field in ['search',*FILTER_KEYS]]

    @app.callback(Output('line-senses','value',allow_duplicate=True),
        Input({'type':'sense-filter','value':ALL},'n_clicks'),
        State('line-senses','value'),prevent_initial_call=True)
    def filter_sense(clicks,current):
        trigger=ctx.triggered_id
        if not any(clicks or []) or not isinstance(trigger,dict):
            raise PreventUpdate
        value=trigger.get('value')
        if value not in SENSE_FILTERS:
            raise PreventUpdate
        return 'all' if current==value else value

    @app.callback(Output('map-data','data'),Output('line-table-source','data'),*[Output(key+'-value','children') for key in CARD_IDS],
        Output('metric-found-hint','children'),Output('found-total','children'),Output('count-kml','children'),Output('count-model','children'),Output('count-both','children'),
        Output('count-only-kml','children'),Output('count-only-model','children'),Output('map-count','children'),
        Output('line-table-caption','children'),Output('line-empty','children'),Output('filter-summary','children'),Output('sense-distribution','children'),Output('table-count','children'),
        Output('bank-gap-indicators','children'),Output('bank-gap-reference','children'),*filter_inputs,Input('column-filters','data'))
    def update_view(search,active,source,bank,senses,found,column_rules):
        rows=current_rows(search,active,source,bank,senses,found,column_rules)
        counts=summarize(rows)
        payload=map_entry.recut({key for r in rows for key in r['drawable_ids']})
        mapped=sum(bool(r['drawable_ids']) for r in rows)
        percent=f'{counts["percent"]:.1f}'.replace('.',',')+'% das ativas deste recorte' if counts['percent'] is not None else 'Nenhuma linha ativa neste recorte'
        filter_labels=[dict(FILTER_OPTIONS[key][1])[value] for key,value in zip(FILTER_KEYS,[active,source,bank,senses,found]) if value!='all']
        if search: filter_labels.insert(0,'Busca: '+search)
        summary=f'{len(rows)} de {len(records)} linhas no recorte'+(' · '+' · '.join(filter_labels) if filter_labels else ' · Todos os cadastros e fontes')+rule_summary(column_rules)
        directions=summarize_directions(rows)
        sense_rows=[direction_summary(direction,label,directions[direction],senses) for direction,label in [('I','Ida'),('V','Volta')]]
        registration=summarize_bank_registration(rows)
        bank_cards=[html.Button([html.Strong(number(registration[key])),html.Span(label)],
            id={'type':'sense-filter','value':'bank_'+key},type='button',n_clicks=0,
            className='card-filter-control bank-gap-card'+(' bank-gap-card--none' if key=='no_senses' else ''),
            title=SENSE_FILTERS['bank_'+key]+'. Clique para filtrar; clique novamente para limpar.',
            **{'aria-label':SENSE_FILTERS['bank_'+key], 'aria-pressed':str(senses=='bank_'+key).lower(),
               'data-bank-gap':key,'data-count':str(registration[key])})
            for key,label in [('no_ida','Sem ida'),('no_volta','Sem volta'),
                              ('no_senses','Sem nenhum')]]
        bank_reference=f"{number(registration['bank'])} linhas do banco neste filtro" if registration['bank'] else 'Nenhuma linha do banco neste filtro'
        return (payload,table_repository.describe([r['id'] for r in rows]),*[number(counts[key]) for key in ['active','active_found','active_missing','outside_found']],percent,
            number(counts['found']),number(counts['kml']),number(counts['model']),number(counts['both']),
            number(counts['only_kml']),number(counts['only_model']),
            f'{payload["featureCount"]} feições',
            f'{len(rows)} linhas distintas · Role para o lado para ver todas as colunas. Clique na linha_id para abrir no mapa.',
            '' if rows else 'Nenhuma linha corresponde aos filtros. Use “Limpar” para voltar ao conjunto completo.',summary,sense_rows,number(len(rows)),bank_cards,bank_reference)

    @app.callback(Output('line-table','data'),Output('line-table','tooltip_data'),
        Input('line-table-source','data'),Input('line-table','derived_filter_query_structure'),Input('line-table','filter_query'),Input('table-drawer','hidden'),
        running=[(Output('export-lines','disabled'),True,False)])
    def filter_columns(reference,expression,query,hidden):
        if hidden: raise PreventUpdate
        filtered=filter_table_rows(table_repository.resolve(reference),expression,query or '')
        tooltips=[{key:{'value':str(row[key]),'type':'text'} for key in ['nome','origem','destino','operadora','itinerario','cadastro_fonte','situacao']} for row in filtered]
        return filtered,tooltips

    @app.callback(Output('selected','data'),Input('map-click','data'),Input('line-table','active_cell'),Input('line-table','data'),Input('close-detail','n_clicks'),Input('line-table-source','data'),State('selected','data'))
    def select_line(event,cell,rows,close,reference,selected):
        visible={r['id'] for r in (rows or [])}
        global_ids=set(reference_ids(reference))
        trigger=ctx.triggered[0]['prop_id']
        if ctx.triggered_id=='close-detail': return None
        if trigger=='line-table-source.data':
            if selected is not None and selected not in global_ids:return None
            raise PreventUpdate
        if trigger=='line-table.data':
            if selected is not None and selected not in visible: return None
            raise PreventUpdate
        if ctx.triggered_id=='map-click' and event:
            chosen=event.get('line_id') or feature_lookup.get(event.get('id'))
            visible=global_ids
        elif trigger=='line-table.active_cell' and cell and cell.get('column_id')=='linha_id':
            chosen=cell.get('row_id')
        else:
            # Re-emitting the previous selection would close the reopened table.
            raise PreventUpdate
        return chosen if chosen in visible else None

    @app.callback(Output('line-table','page_current'),Output('line-table','active_cell'),Input('line-table','data'),Input('close-detail','n_clicks'),Input('line-table','filter_query'),Input('table-toggle','n_clicks'))
    def reset_selection_cell(rows,close,query,toggle):
        # Allow the same ID to be clicked again after reopening, on the same page.
        return (no_update if ctx.triggered_id=='table-toggle' else 0),None

    @app.callback(Output('line-table','filter_query'),Input('table-clear-filters','n_clicks'),prevent_initial_call=True)
    def clear_table_filters(clicks):
        if not clicks: raise PreventUpdate
        return ''

    @app.callback(Output('table-filter-count','children'),Input('line-table','derived_virtual_row_ids'),Input('line-table-source','data'),Input('line-table','filter_query'))
    def table_filter_count(ids,rows,query):
        total=reference_count(rows)
        if ids==[] and total and not query:return 'Carregando tabela…'
        visible=total if ids is None else len(ids)
        return f'{visible} de {total} linhas na tabela'+(' · Nenhum resultado para estes filtros' if visible==0 and total else '')

    @app.callback(Output('line-detail','children'),Output('line-inspection','style'),Output('line-map-layout','className'),
                  Output('line-table','style_data_conditional'),Output('expand-map','children'),Output('expand-map','aria-expanded'),Output('line-overview','style'),Input('selected','data'),Input('expand-map','n_clicks'))
    def detail(selected,expanded):
        row=lookup.get(selected); expanded=bool((expanded or 0)%2)
        layout='shell lines-page map-scene line-registry-page restored-layout sidenav-layout'+(' has-selection' if row else '')+(' is-expanded' if expanded else '')
        styles=[{'if':{'state':'active'},'backgroundColor':'rgba(30,104,159,.32)','border':'1px solid #47c8e5'},
                {'if':{'filter_query':'{ativa} = "Fora da lista"','column_id':'ativa'},'color':'#ef8a3a'},
                {'if':{'filter_query':'{situacao} = "Todos os sentidos identificados"','column_id':'situacao'},'color':'#40c548'},
                {'if':{'filter_query':'{situacao} = "Só parte dos sentidos identificada"','column_id':'situacao'},'color':'#ef8a3a'},
                {'if':{'filter_query':'{situacao} = "Nenhum sentido identificado"','column_id':'situacao'},'color':'#ff7b75'},
                {'if':{'filter_query':'{banco} = "Ausente"','column_id':'banco'},'color':'#f2b66f'},
                {'if':{'filter_query':'{situacao_cadastral} = "Inativa"','column_id':'situacao_cadastral'},'color':'#d9adb1'},
                *yes_no_styles(REGISTRY_BOOL_COLUMNS)]
        if not row: return [],{'display':'none'},layout,styles,'Mostrar painéis' if expanded else 'Ocultar painéis',str(not expanded).lower(),{}
        styles.append({'if':{'filter_query':'{id} = '+json.dumps(selected)},'backgroundColor':'rgba(30,104,159,.32)'})
        return line_detail(row),{},layout,styles,'Mostrar painéis' if expanded else 'Ocultar painéis',str(not expanded).lower(),{'display':'none'}

    @app.callback(Output('scene-chart','children'),*filter_inputs,Input('column-filters','data'))
    def chart(search,active,source,bank,senses,found,column_rules):
        rows=current_rows(search,active,source,bank,senses,found,column_rules)
        return panel('Ida e volta por linha',presence_matrix(rows,dataset['rows'],selectable=True),meta=f'{len(rows)} linhas',
            note='Para cada linha, veja em quais fontes a ida e a volta foram identificadas.')

    @app.callback(Output('map-click','data'),Input({'type':'choose-line','line':ALL},'n_clicks'),prevent_initial_call=True)
    def choose_line(clicks):
        if not any(clicks) or not isinstance(ctx.triggered_id,dict):
            raise PreventUpdate
        return {'line_id':ctx.triggered_id['line']}

    register_scene_callbacks(app)

    @app.callback(Output('line-download','data'),Input('export-lines','n_clicks'),State('line-table','derived_virtual_row_ids'),
        State('line-table','data'),State('line-table','derived_filter_query_structure'),State('line-table','filter_query'),State('line-table','selected_row_ids'),
        *filter_states,State('column-filters','data'),prevent_initial_call=True)
    def download(clicks,table_ids,loaded_rows,expression,query,checked_ids,*filters):
        if not clicks: raise PreventUpdate
        rows=current_rows(*filters)
        rows=export_table_rows(rows,table_ids,loaded_rows,
            lambda current:[column_values[row['id']] for row in current],expression,query or '',checked_ids)
        return dict(content=export_inventory(rows,extra_fields=dataset.get('registry_extra_fields',[])),filename=('DEMONSTRACAO_' if dataset['demo'] else '')+'tabela_geral_linhas.csv',type='text/csv;charset=utf-8')

    app.clientside_callback(ClientsideFunction(namespace='rota',function_name='render'),Output('map-result','data'),Input('map-data','data'),Input('selected','data'),Input('elevation','value'),Input('layers','value'),Input('fit-map','n_clicks'),Input('toggle-3d','n_clicks'),Input('map-theme','value'))
    app.clientside_callback(ClientsideFunction(namespace='rota',function_name='sceneChanged'),Output('scene-result','data'),Input('line-map-layout','className'))
    app._line_records=records
    app._line_dataset=dataset
    return app
