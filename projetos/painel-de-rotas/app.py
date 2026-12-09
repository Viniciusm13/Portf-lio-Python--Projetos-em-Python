"""ROTAS — Página 3. Servidor de visualização sem ArcGIS."""
from __future__ import annotations
import argparse
import base64
import json
import os
import threading
import uuid
from collections import Counter, OrderedDict
from pathlib import Path
from dash import Dash, html, dcc, dash_table, Input, Output, State, ctx, no_update, ClientsideFunction
from dash.exceptions import PreventUpdate
from rotas.data import DataError, load_directory, load_upload, empty_dataset, filter_rows, export_csv, export_geojson
from rotas.demo import demo_dataset
from rotas.ui import navigation

ROOT = Path(__file__).resolve().parent
FILTERS = [('operacao','Operação'),('fonte','Fonte da geometria'),('sentido','Sentido'),('cobertura','Cobertura'),('network_analyst','Network Analyst')]
PALETTE = ['#47c8e5','#edb67e','#b49af4','#82c8b4','#e48ba6','#83a7ee']

class Repository:
    """Opaque handles keep data on the server; uploads never mutate another session."""
    def __init__(self, initial):
        self.cache, self.lock = OrderedDict(), threading.RLock()
        self.initial = self.put(initial)
    def put(self, dataset):
        with self.lock:
            key = uuid.uuid4().hex
            self.cache[key] = dataset
            while len(self.cache) > 9:
                old = next(k for k in self.cache if k != self.initial)
                self.cache.pop(old)
            return key
    def get(self, key):
        with self.lock:
            if key not in self.cache:
                raise DataError('Esta importação expirou. Importe o pacote novamente.')
            self.cache.move_to_end(key)
            return self.cache[key]

def fmt(number, digits=0):
    return f'{number:,.{digits}f}'.replace(',','X').replace('.',',').replace('X','.')

def stat(label, id, hint):
    return html.Div([html.Span(label,className='stat-label'),html.Strong('—',id=id),html.Small(hint)],className='stat')

def create_app(initial=None, startup_error='', server=True, url_base_pathname='/'):
    repo = Repository(initial if initial is not None else empty_dataset())
    app = Dash(__name__,server=server,url_base_pathname=url_base_pathname,assets_folder=str(ROOT/'assets'),title='ROTAS | Rotas totais',
               assets_ignore=r'(01-maplibre\.js|02-deck\.js|maplibre\.css)', external_scripts=['/assets/vendor/01-maplibre.js'],
               external_stylesheets=['/assets/vendor/maplibre.css'],update_title=None,
               meta_tags=[{'name':'viewport','content':'width=device-width, initial-scale=1'}])
    app.server.config['MAX_CONTENT_LENGTH'] = 145*1024*1024
    app.layout = html.Div([
        dcc.Store(id='dataset',data=repo.initial),dcc.Store(id='map-data'),dcc.Store(id='map-click'),
        dcc.Store(id='selected'),dcc.Store(id='map-result'),dcc.Download(id='download'),
        navigation('routes'),
        html.Div([
            html.Div([html.P('Rotas / Exploração geográfica',className='breadcrumb'),html.H1('Rotas totais'),
                      html.P('Explore as rotas, compare as fontes e inspecione cada feição.',className='subtitle')]),
            html.Div([html.Button('Ver demonstração',id='demo',className='button quiet'),
                      dcc.Upload(id='upload',children=html.Button('Importar pacote',className='button primary'),
                                 accept='.zip,.geojson,.json',multiple=False,max_size=100*1024*1024)],className='title-actions')],className='page-heading'),
        html.Div(id='dataset-banner',className='dataset-banner',role='status'),
        html.Div(startup_error,id='import-message',role='status',className='import-message'),
        html.Section([stat('Feições no recorte','k-features','Cada geometria é preservada'),
                      stat('Linhas distintas','k-lines','Identificador linha_id'),
                      stat('Sentidos distintos','k-directions','Identificador linha_sentido'),
                      stat('KM informados','k-km','Soma por feição do campo mapeado')],className='stats',**{'aria-label':'Indicadores do recorte'}),
        html.Div([
            html.Aside([
                html.Div([html.H2('Recorte de análise'),html.Button('Limpar',id='reset',className='text-button')],className='section-title'),
                html.Label('Buscar rota',htmlFor='search'),dcc.Input(id='search',placeholder='Linha, município, atributo…',value='',debounce=.25,type='search',className='search'),
                *[html.Div([html.Label(label,htmlFor='f-'+key),dcc.Dropdown(id='f-'+key,options=[],multi=True,placeholder='Todos',className='filter-select')],className='filter-field') for key,label in FILTERS],
                dcc.Checklist(id='repeated',options=[{'label':' Apenas sentidos com múltiplas feições na base','value':'yes'}],value=[],className='checklist'),
                html.Div([html.Strong('As feições permanecem independentes.'),html.P('Repetição de linha_sentido não define, por si só, uma duplicidade inválida.')],className='filter-note'),
                html.Details([html.Summary('Dados e compatibilidade'),html.Div(id='data-report')],className='data-report')],className='filters panel'),
            html.Section([
                html.Div([html.Div([html.H2('Mapa de rotas'),html.Span(id='map-count',className='muted')]),
                          html.Div([dcc.RadioItems(id='map-theme',options=[{'label':'Mapa','value':'map'},{'label':'Satélite','value':'satellite'}],value='satellite',inline=True,className='theme-picker'),html.Button('Enquadrar',id='fit-map',className='map-button'),html.Button('Vista 2D',id='toggle-3d',className='map-button')],className='map-actions')],className='map-heading'),
                html.Div([html.Div(id='map',**{'aria-label':'Mapa interativo; os mesmos dados estão na tabela abaixo'}),
                          html.Div('Carregando mapa…',id='map-status',className='map-status',role='status'),
                          html.Div([html.Span('região ilustrativa em relevo',id='view-label'),html.Small('Arraste para mover · Shift + arraste para girar e inclinar')],className='map-caption'),
                          html.Div(id='legend',className='legend'),html.Div(id='map-tooltip',className='map-tooltip')],className='map-frame'),
                html.Div([html.Div([html.Label('Intensidade do relevo',htmlFor='elevation'),
                                    dcc.Slider(id='elevation',min=1,max=6,step=.5,value=1,marks={1:'1×',3:'3×',6:'6×'},tooltip={'placement':'top'})],className='elevation-control'),
                          dcc.Checklist(id='layers',options=[{'label':' Rotas','value':'routes'},{'label':' Extremos da seleção','value':'endpoints'},{'label':' Mapa-base','value':'basemap'}],value=['routes','endpoints','basemap'],inline=True,className='layer-switches')],className='map-footer'),
                html.P([html.Span('Carregando elevação real…',id='terrain-status'), html.Br(), 'Rotas apoiadas no terreno. Base elevada e escala vertical são visuais; coordenadas e KM permanecem intactos.'],className='map-disclaimer')],className='map-panel panel'),
            html.Aside([html.Div([html.H2('Inspeção da feição'),html.Span('↗',className='inspection-icon')],className='section-title'),
                        html.Div(id='detail'),html.Div([html.H3('Distribuição por fonte'),html.Div(id='source-chart')],className='source-distribution')],className='inspection panel')],className='workspace'),
        html.Section([
            html.Div([html.Div([html.H2('Feições da camada final'),html.P(id='table-caption',className='muted')]),
                      html.Div([html.Button('Exportar CSV',id='export-csv',className='button quiet'),html.Button('Exportar GeoJSON',id='export-geo',className='button quiet')],className='export-actions')],className='table-heading'),
            dash_table.DataTable(id='route-table',columns=[{'name':label,'id':key} for key,label in
                [('linha_id','Linha'),('linha_sentido','Linha / sentido'),('fonte','Fonte'),('operacao','Operação'),('sentido','Sentido'),('km','KM informado'),('cobertura','Cobertura'),('network_analyst','Network Analyst')]],
                data=[],page_size=8,sort_action='native',cell_selectable=True,style_table={'overflowX':'auto'},
                style_cell={'backgroundColor':'rgba(18,20,24,0.40)','color':'#d4e1e9','border':'none','borderBottom':'1px solid rgba(190,206,221,0.09)','padding':'14px 16px','fontFamily':'Avenir Next, Segoe UI, sans-serif','fontSize':12,'textAlign':'left','minWidth':100,'maxWidth':240,'overflow':'hidden','textOverflow':'ellipsis'},
                style_header={'backgroundColor':'rgba(39,43,49,0.58)','color':'#9fb3bf','fontWeight':'500','fontSize':11},
                style_data_conditional=[{'if':{'state':'active'},'backgroundColor':'rgba(43,105,146,0.46)','border':'1px solid #47c8e5'}]),
            html.P(id='empty-result',className='empty-result',role='status')],className='table-panel panel'),
        html.Footer([html.Span('ROTAS / Rotas'),html.Span('Visualização independente da preparação ArcGIS')],className='footer')],className='shell')

    @app.callback(Output('dataset','data'),Output('import-message','children'),Input('upload','contents'),Input('demo','n_clicks'),State('upload','filename'),prevent_initial_call=True)
    def import_data(contents, _, filename):
        try:
            if ctx.triggered_id=='demo':
                return repo.put(demo_dataset()),'Demonstração ativada. Trajetos e valores são fictícios.'
            if not contents: raise PreventUpdate
            _,encoded=contents.split(',',1)
            dataset=load_upload(base64.b64decode(encoded,validate=True),filename or '')
            return repo.put(dataset),f'Importado: {filename}. Dados disponíveis nesta sessão; o arquivo original não foi alterado.'
        except (DataError,ValueError,TypeError) as exc:
            return no_update,'Não foi possível importar: '+str(exc)

    outputs=[Output('f-'+key,'options') for key,_ in FILTERS]+[Output('f-'+key,'value') for key,_ in FILTERS]
    @app.callback(*outputs,Output('search','value'),Output('repeated','value'),Input('dataset','data'),Input('reset','n_clicks'))
    def options(token,_):
        try: rows=repo.get(token)['rows']
        except DataError: rows=[]
        choices=[[{'label':v or 'Não informado','value':v} for v in sorted({r[key] for r in rows})] for key,_ in FILTERS]
        return (*choices,*[[] for _ in FILTERS],'',[])

    def current_rows(token,search,*values):
        dataset=repo.get(token)
        return dataset,filter_rows(dataset,search,{key:values[i] for i,(key,_) in enumerate(FILTERS)},bool(values[-1]))
    filter_inputs=[Input('search','value')]+[Input('f-'+key,'value') for key,_ in FILTERS]+[Input('repeated','value')]
    filter_states=[State('search','value')]+[State('f-'+key,'value') for key,_ in FILTERS]+[State('repeated','value')]

    @app.callback(Output('map-data','data'),Output('route-table','data'),Output('k-features','children'),Output('k-lines','children'),Output('k-directions','children'),Output('k-km','children'),Output('map-count','children'),Output('source-chart','children'),Output('legend','children'),Output('dataset-banner','children'),Output('data-report','children'),Output('table-caption','children'),Output('empty-result','children'),Input('dataset','data'),*filter_inputs)
    def update_view(token,search,*values):
        try: dataset,rows=current_rows(token,search,*values); error=''
        except DataError as exc: dataset,rows,error=empty_dataset(),[],str(exc)
        counts=Counter(r['fonte'] or 'Não informado' for r in rows)
        sources=sorted({r['fonte'] or 'Não informado' for r in dataset['rows']})
        colors={s:PALETTE[i%len(PALETTE)] for i,s in enumerate(sources)}
        paths=[dict(id=r['id'],geometry=dataset['collection']['features'][r['index']].get('geometry'),linha_id=r['linha_id'],linha_sentido=r['linha_sentido'],fonte=r['fonte'] or 'Não informado',km=r['km'],operacao=r['operacao']) for r in rows if r['drawable']]
        payload=dict(features=paths,colors=colors,fingerprint=dataset['fingerprint'])
        bars=[html.Div([html.Div([html.Span(source),html.Strong(str(count))],className='bar-label'),html.Div(html.Div(style={'width':f'{count/max(1,len(rows))*100}%','background':colors[source]}),className='bar-track')],className='source-bar') for source,count in counts.items()]
        legend=[html.Span([html.I(style={'background':colors[s]}),s]) for s in counts]
        kms=[r['km_value'] for r in rows if r['km_value'] is not None]
        banner=[html.Span('Demonstração • trajetos e valores fictícios' if dataset['demo'] else dataset['status'],className='badge'),html.Span(dataset['name'])]
        if not dataset['rows']: banner=[html.Span(error or 'Aguardando o pacote original. Importe os dados processados ou abra a demonstração.')]
        report=[html.P(note) for note in dataset['notes']]
        report += [html.P(f'{name}.csv: {count} registros lidos, sem associação automática.') for name,count in dataset['tables'].items()]
        report += [html.P(f'KM válido em {len(kms)} de {len(rows)} feições. A soma inclui múltiplas feições de um mesmo sentido.'),html.P('Cobertura e Network Analyst exibem resultados preparados. A equivalência com as regras originais depende da integração do pacote.')]
        table=[{key:r[key] for key in ['id',*dataset['fields']]} for r in rows]
        return (payload,table,fmt(len(rows)),fmt(len({r['linha_id'] for r in rows if r['linha_id']})),fmt(len({r['linha_sentido'] for r in rows if r['linha_sentido']})),fmt(sum(kms),1) if kms else '—',f'{len(paths)} rotas exibíveis',bars or html.P('Sem feições no recorte.',className='muted'),legend,banner,report,f'{len(rows)} de {len(dataset["rows"])} feições. Clique em uma célula para inspecionar.','' if rows else 'Nenhuma feição neste recorte. Limpe os filtros ou importe um pacote de dados.')

    @app.callback(Output('selected','data'),Input('map-click','data'),Input('route-table','active_cell'),Input('route-table','data'),State('selected','data'))
    def select_feature(map_event,cell,rows,selected):
        ids={r['id'] for r in rows}
        if ctx.triggered_id=='map-click' and map_event: chosen=map_event.get('id')
        elif ctx.triggered_id=='route-table' and ctx.triggered[0]['prop_id'].endswith('active_cell') and cell: chosen=cell.get('row_id')
        else: chosen=selected
        return chosen if chosen in ids else None

    @app.callback(Output('route-table','page_current'),Input('route-table','data'))
    def reset_table_page(_):
        return 0

    @app.callback(Output('route-table','style_data_conditional'),Input('selected','data'))
    def highlight_row(selected):
        styles=[{'if':{'state':'active'},'backgroundColor':'rgba(43,105,146,0.46)','border':'1px solid #47c8e5'}]
        if selected:
            styles.append({'if':{'filter_query':'{id} = '+json.dumps(selected)},
                           'backgroundColor':'rgba(43,105,146,0.46)','color':'#edf8fc'})
        return styles

    @app.callback(Output('detail','children'),Input('selected','data'),Input('dataset','data'))
    def detail(selected,token):
        try: dataset=repo.get(token)
        except DataError as exc: return html.P(str(exc))
        row=next((r for r in dataset['rows'] if r['id']==selected),None)
        if row is None:
            return html.Div([html.Div('⌁',className='route-symbol'),html.H3('Cada rota, em detalhe'),html.P('Selecione uma feição no mapa ou na tabela para ver os atributos e aproximar o trajeto.')],className='inspection-empty')
        props=row['properties']
        pairs=[('Sentido',row['linha_sentido']),('Fonte',row['fonte']),('Operação',row['operacao']),('KM informado',row['km']),('Cobertura',row['cobertura']),('Network Analyst',row['network_analyst'])]
        return html.Div([html.Span('Linha selecionada',className='muted'),html.H3(row['linha_id'] or 'Sem linha_id',className='selected-title'),html.P(' → '.join(str(props[k]) for k in ('origem','destino') if props.get(k)),className='route-name'),html.Dl([html.Div([html.Dt(label),html.Dd(value or 'Não informado')]) for label,value in pairs]),html.Details([html.Summary('Todos os atributos'),html.Pre(json.dumps(props,ensure_ascii=False,indent=2))],className='raw-properties')])

    @app.callback(Output('download','data'),Input('export-csv','n_clicks'),Input('export-geo','n_clicks'),State('dataset','data'),*filter_states,prevent_initial_call=True)
    def download(_,__,token,search,*values):
        try: dataset,rows=current_rows(token,search,*values)
        except DataError: raise PreventUpdate
        prefix='DEMONSTRACAO_' if dataset['demo'] else ''
        if ctx.triggered_id=='export-csv': return dict(content=export_csv(dataset,rows),filename=prefix+'camada_final_recorte.csv',type='text/csv;charset=utf-8')
        return dict(content=export_geojson(dataset,rows),filename=prefix+'camada_final_recorte.geojson',type='application/geo+json')

    app.clientside_callback(ClientsideFunction(namespace='rota',function_name='render'),Output('map-result','data'),Input('map-data','data'),Input('selected','data'),Input('elevation','value'),Input('layers','value'),Input('fit-map','n_clicks'),Input('toggle-3d','n_clicks'),Input('map-theme','value'))
    app._repository=repo
    return app

def create_dashboard(initial=None, startup_error='', demo_bundle=None, analysis_bundle=None):
    from rotas.lines_page import create_lines_app
    from rotas.kml_page import create_kml_app
    from rotas.model_page import create_model_app
    from rotas.totals_page import create_totals_app
    from rotas.totals_demo import demo_totals_dataset
    if analysis_bundle is not None:
        from rotas.source_page import create_source_app
        dataset=analysis_bundle['dataset']
        routes=create_totals_app(Repository(dataset),startup_error=startup_error)
        dashboard=create_lines_app(routes.server,inventory=(analysis_bundle['lines'],dataset))
        dashboard._routes_app=routes
        dashboard._kml_app=create_source_app(routes.server,analysis_bundle['kml'],page='kml',demo=False)
        dashboard._model_app=create_source_app(routes.server,analysis_bundle['model'],page='model',demo=False)
        return dashboard
    dataset=initial if initial is not None else empty_dataset() if startup_error else demo_totals_dataset()
    if demo_bundle is not None: dataset=demo_bundle['dataset']
    from copy import deepcopy
    routes = create_totals_app(Repository(dataset),startup_error=startup_error,
        demo_factory=(lambda:deepcopy(demo_bundle['dataset'])) if demo_bundle is not None else None)
    dashboard = create_lines_app(routes.server,inventory=(demo_bundle['lines'],demo_bundle['line_dataset']) if demo_bundle is not None else None)
    dashboard._routes_app = routes
    dashboard._kml_app = create_kml_app(routes.server,records=demo_bundle['kml'] if demo_bundle is not None else None)
    dashboard._model_app = create_model_app(routes.server,records=demo_bundle['model'] if demo_bundle is not None else None)
    return dashboard


def main():
    from rotas.visual_demo import make_visual_demo
    dashboard = create_dashboard(demo_bundle=make_visual_demo())
    dashboard.run(host="127.0.0.1", port=8050, debug=False)


if __name__ == "__main__":
    main()
