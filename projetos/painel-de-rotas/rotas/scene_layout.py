"""Mapa contínuo, instrumentos laterais e tabela em uma gaveta inferior."""
from dash import html, dcc, dash_table
from .ui import navigation
from .lines import COLORS


def metric(label, key, hint):
    return html.Button([html.Span(label,className='stat-label'),html.Strong('—',id=key+'-value'),html.Small(hint,id=key+'-hint')],
        id=key,className='stat metric-card',title='Filtrar por este indicador')


def default_overview():
    return [
                html.Section([
                    html.Div([html.I(className='section-beacon'),html.H2('Total de linhas encontradas')],className='scene-section-title'),
                    html.Button([html.Strong('—',id='found-total'),html.Span('linha_id distintas')],
                        id='source-total',className='source-total venn-total',title='Mostrar todas as linhas encontradas'),
                    html.Div([
                        html.Button([html.Span('No KML'),html.Strong('—',id='count-kml')],id='source-kml',
                            className='venn-source venn-source--kml',title='Todas as linhas do KML, incluindo as que estão no modelo'),
                        html.Button([html.Span('No modelo'),html.Strong('—',id='count-model')],id='source-model',
                            className='venn-source venn-source--model',title='Todas as linhas do modelo, incluindo as que estão no KML')],className='venn-source-totals'),
                    html.Div([
                        html.Img(src='/assets/65-source-venn.svg',className='source-venn-art',alt='Dois conjuntos sobrepostos: KML e modelo. A interseção representa as linhas presentes nos dois.'),
                        html.Button([html.Strong('—',id='count-only-kml'),html.Span('Só KML')],id='source-only-kml',
                            className='venn-region venn-region--kml',title='Filtrar linhas encontradas apenas no KML'),
                        html.Button([html.Strong('—',id='count-both'),html.Span('Nos dois')],id='source-both',
                            className='venn-region venn-region--both',title='Filtrar linhas presentes no KML e no modelo'),
                        html.Button([html.Strong('—',id='count-only-model'),html.Span('Só modelo')],id='source-only-model',
                            className='venn-region venn-region--model',title='Filtrar linhas encontradas apenas no modelo')],className='source-venn'),
                    html.P('As linhas da interseção entram no total de cada fonte. No total distinto, cada linha conta uma vez.',className='source-totals'),
                    html.P('Clique nos números para filtrar.',className='venn-help')],className='panel line-sources',**{'aria-label':'Linhas encontradas no KML e no modelo'}),
                html.Div([
                html.Section([
                    html.Div([html.I(className='section-beacon'),html.H2('Cadastro de sentidos no banco')],className='scene-section-title'),
                    html.P(id='bank-gap-reference',className='bank-gap-reference'),
                    html.Div(id='bank-gap-indicators',className='bank-gap-indicators'),
                    html.P('“Sem nenhum” já está incluído nos outros dois. Não some os três valores.',className='bank-gap-note')
                ],className='panel bank-registration'),
                html.Section([html.Div([html.I(className='section-beacon'),html.H2('Ida e volta: banco e fontes')],className='scene-section-title'),
                    html.Div(id='sense-distribution'),
                    html.Div([html.Span([html.I(className='direction-key direction-segment--'+key,**{'aria-hidden':'true'}),label])
                        for key,label in [('only_kml','Só KML'),('both','KML e modelo'),('only_model','Só modelo'),('missing','Sentido ainda não encontrado')]],
                        className='direction-legend'),
                    html.P('Cada linha conta uma vez em cada sentido. Os totais por fonte incluem as linhas compartilhadas.',className='muted')],className='panel sense-overview')
                ],className='direction-analysis')]


def create_scene_layout(filter_options, *, page="lines", title="Análise de linhas",
        metrics=None, overview=None, section_title="Comparação com a lista de ativas",
        detail_title="Resumo da linha", table_title="Linhas do recorte",
        table_note="Uma linha por linha_id. ‘Fora da lista’ não significa necessariamente inativa. Sentidos comparados com o cadastro do banco.",
        columns=None, legend=None, map_settings=None, extra_exports=None,
        search_label='Buscar linha', search_placeholder='Buscar linha ou trajeto',data_badge=None,extra_note=None,table_options=None):
    metrics = metrics or [("Total de linhas ativas","metric-active","Total de linhas da tabela de ativas"),
        ("Linhas ativas encontradas","metric-found","Encontradas em pelo menos uma das duas fontes"),
        ("Linhas ativas não encontradas","metric-missing","Não aparecem em nenhuma das duas fontes"),
        ("Linhas encontradas fora da tabela de linhas ativas","metric-outside","Existem no KML ou no modelo")]
    columns = columns or [("linha_id","Linha"),("nome","Trajeto"),("ativa","Lista de ativas"),("banco","Banco"),("kml","KML"),("modelo","Modelo"),("sentidos","Sentidos identificados / cadastrados"),("situacao","Identificação dos sentidos"),("feicoes","Feições")]
    table_config=dict(columns=[{'id':key,'name':name} for key,name in columns],
        data=[],page_action='none',page_current=0,virtualization=True,
        fixed_rows={'headers':True},fixed_columns={'headers':True,'data':1},
        sort_action='native',sort_mode='multi',cell_selectable=True,
        row_selectable='multi',selected_row_ids=[],selected_rows=[],
        style_table={'overflowX':'auto'},
        style_cell={'backgroundColor':'rgba(9,20,32,.25)','color':'#d4e1e9','border':'none','borderBottom':'1px solid rgba(69,135,189,.12)','padding':'9px 14px','fontFamily':'Barlow, Helvetica Neue, Arial, sans-serif','fontSize':14,'textAlign':'left','minWidth':80,'maxWidth':280,'whiteSpace':'nowrap','overflow':'hidden','textOverflow':'ellipsis'},
        style_header={'backgroundColor':'rgba(15,41,64,.60)','color':'#9ebacd','fontWeight':'500','fontSize':13,'borderBottom':'1px solid rgba(69,135,189,.2)'},
        style_cell_conditional=[{'if':{'column_id':'nome'},'minWidth':230},{'if':{'column_id':'linha_id'},'fontWeight':600,'color':'#d7efff','fontFamily':'IBM Plex Mono, ui-monospace, monospace','fontSize':13}])
    table_config.update(table_options or {})
    split_line_panels = page == 'lines' and overview is None
    overview_panels = default_overview() if overview is None else overview
    left_analysis = html.Div(overview_panels[0],className='scene-chart scene-chart--first') if split_line_panels else html.Div(id='scene-chart',className='scene-chart')
    right_analysis = [overview_panels[1],html.Div(id='scene-chart',className='scene-chart')] if split_line_panels else overview_panels
    return html.Div([
        dcc.Store(id='map-data'),dcc.Store(id='map-click'),dcc.Store(id='selected'),dcc.Store(id='map-result'),dcc.Store(id='scene-result'),dcc.Download(id='line-download'),
        html.Div([html.Div(id='map',**{'aria-label':'Mapa 3D de região ilustrativa e suas linhas. Os registros também estão na tabela.'}),
            html.Div('Carregando mapa…',id='map-status',className='map-status',role='status'),
            html.Div(id='map-tooltip',className='map-tooltip')],className='scene-map'),
        html.Div(className='scene-vignette',**{'aria-hidden':'true'}),
        navigation(page),
        html.Div([
            html.Div([html.H1(title),data_badge if data_badge is not None else html.Span('Dados fictícios',className='scene-demo',title='Cadastros, sentidos e trajetos ilustrativos. A base real será integrada depois.')],className='scene-title'),
            html.Div([html.Label(search_label,htmlFor='line-search',className='sr-only'),dcc.Input(id='line-search',type='search',value='',debounce=.25,placeholder=search_placeholder,className='search'),
                html.Button('Filtros',id='filter-toggle',className='button quiet',**{'aria-expanded':'false','aria-controls':'filter-panel'}),
                html.Button('Limpar',id='line-reset',className='text-button',title='Limpar todos os filtros')],className='scene-search'),
            html.Div(id='filter-summary',className='filter-summary',role='status'),
            dcc.RadioItems(id='map-theme',options=[{'label':'Mapa','value':'map'},{'label':'Satélite','value':'satellite'}],value='satellite',inline=True,className='theme-picker')],className='scene-toolbar panel'),
        html.Section([
            html.Div([html.H2('Filtros de análise'),html.Button('Fechar filtros',id='filter-close',className='text-button')],className='line-filter-heading'),
            html.Div([html.Div([html.Label(label,htmlFor='line-'+key),dcc.Dropdown(id='line-'+key,options=[{'value':value,'label':text} for value,text in choices],value='all',clearable=False,searchable=False,className='filter-select')],className='filter-field') for key,(label,choices) in filter_options.items()],className='line-filter-grid'),
            html.P('Os filtros atualizam indicadores, mapa e tabela juntos.',className='filter-help')],id='filter-panel',className='panel line-filters',hidden=True),
        html.Aside([
            *([left_analysis] if split_line_panels else []),
            html.Div([html.I(className='section-beacon'),html.H2(section_title)],className='scene-section-title'),
            html.Section([metric(*item) for item in metrics],className='stats line-stats',**{'aria-label':'Indicadores do recorte'}),
            *([] if page=='lines' else [html.Div([html.Span('Além do mapa',className='aside-note-title'),*(extra_note or []),html.P(id='map-absence')],className='panel scene-note')]),
            *([] if split_line_panels else [left_analysis])],className='scene-left'),
        html.Aside([
            html.Div(right_analysis,id='line-overview'),
            html.Section([html.Div([html.H2(detail_title),html.Button('Voltar',id='close-detail',className='text-button',title='Voltar à visão geral')],className='section-title'),
                html.Div(id='line-detail',**{'aria-live':'polite'})],id='line-inspection',className='inspection panel',style={'display':'none'})],className='scene-right'),
        html.Div(className='settings-backdrop', **{'aria-hidden':'true'}),
        html.Div([
            html.Div([
                html.Span('região ilustrativa em relevo',id='view-label',className='dock-view-label'),
                html.Div([
                    html.Div([html.Span([html.I(style={'background':color}),source]) for source,color in (legend or COLORS).items()],id='dock-legend',className='dock-map-legend'),
                    html.Span([html.I(),html.Span('Limite da região ilustrativa')],id='state-boundary-legend',className='dock-boundary-legend',title='Limite da região ilustrativa',**{'aria-label':'Limite da região ilustrativa'})
                ],className='dock-map-legend-group'),
                html.Span(id='map-count',className='dock-map-count'),
                html.Small('Arraste para mover · Shift + arraste: girar/inclinar',className='dock-map-help')],className='dock-context'),
            html.Div([
            html.Button([html.Span('Ver tabela',id='table-toggle-label'),html.Strong('—',id='table-count')],id='table-toggle',className='button primary table-toggle',**{'aria-expanded':'false','aria-controls':'table-drawer'}),
            html.Div(className='dock-divider'),html.Button('Enquadrar região',id='fit-map',className='map-button'),
            html.Button('Vista 2D',id='toggle-3d',className='map-button'),
            html.Button('Ocultar painéis',id='expand-map',className='map-button',**{'aria-expanded':'true'}),
            html.Details([html.Summary('Controles do mapa'),html.Div([
                html.Div([html.H2('Controles do mapa'),html.Button('Fechar',type='button',
                    className='text-button map-settings-close',**{'aria-label':'Fechar controles do mapa'})],className='settings-panel-heading'),
                *(map_settings or []),
                html.Div([html.Label('Intensidade do relevo',htmlFor='elevation'),dcc.Slider(id='elevation',min=1,max=6,step=.5,value=1,marks={1:'1×',3:'3×',6:'6×'},tooltip={'placement':'top'})],className='elevation-control'),
                dcc.Checklist(id='layers',options=[{'label':' Rotas','value':'routes'},{'label':' Extremos em destaque','value':'endpoints'},{'label':' Limite da região ilustrativa','value':'state-boundary'},{'label':' Mapa-base','value':'basemap'}],value=['routes','endpoints','state-boundary','basemap'],className='layer-switches'),
                html.P('Carregando elevação real…',id='terrain-status',className='terrain-status'),
                html.Section([
                    html.H3('Como usar o mapa'),
                    html.Ul([
                        html.Li([html.Span(html.Kbd('Arrastar'),className='map-gesture-keys'),html.Span('Mover o mapa')]),
                        html.Li([html.Span([html.Kbd('Shift'),html.Span('+'),html.Kbd('Arrastar')],className='map-gesture-keys'),html.Span('Girar e inclinar')]),
                        html.Li([html.Span([html.Kbd('Ctrl'),html.Span('ou'),html.Kbd('⌘',title='Command no Mac'),html.Span('+'),html.Kbd('Clique')],className='map-gesture-keys'),html.Span('Ver lista de traçados sobrepostos')]),
                        html.Li([html.Span(html.Kbd('Clique'),className='map-gesture-keys'),html.Span('Selecionar um traçado')])
                    ])
                ],className='map-gesture-help',**{'aria-label':'Atalhos do mapa'})],className='scene-settings-panel panel')],className='scene-settings')],className='scene-dock-actions')],className='scene-dock panel'),
        html.Div(className='table-backdrop', **{'aria-hidden':'true'}),
        html.Section([
            html.Div([html.Div([html.H2(table_title),html.P(id='line-table-caption',className='muted')]),
                html.Div([html.Details([html.Summary('Exportar',className='button quiet'),
                        html.Div([html.Button('CSV',id='export-lines',className='button quiet'),*(extra_exports or [])],className='export-menu')],className='export-dropdown'),
                    html.Button('Desmarcar todas',id='table-clear-selection',type='button',className='button quiet',
                        title='Remover as marcações de exportação',**{'aria-label':'Desmarcar todas as linhas'}),
                    html.Button('Expandir tabela',id='table-expand',className='button quiet'),html.Button('Fechar tabela',id='table-close',className='button quiet')],className='export-actions')],className='table-heading'),
            html.Div([dash_table.DataTable(id='line-table',**table_config),
                html.P(id='line-empty',className='empty-result',role='status'),
                *([html.P(table_note,className='line-table-note')] if table_note else [])],className='table-scroll')],id='table-drawer',className='table-panel panel table-drawer',hidden=True,
                    role='dialog', **{'aria-label':table_title,'aria-modal':'true'})
    ],id='line-map-layout',className='shell lines-page map-scene'+({'lines':' line-registry-page','kml':' kml-page','model':' model-page','routes':' totals-page'}.get(page,'')))
