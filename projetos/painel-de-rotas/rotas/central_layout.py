"""Modelo 6: lista, mapa e inspeção pertencem à mesma estação de trabalho.

Reutiliza os controles existentes e seus IDs para manter filtros e exportações.
"""
from dash import html, dcc
from .help_content import explanation, FILTER_ACTION


def find(root, *, id=None, css=None):
    if id is not None and getattr(root, 'id', None) == id:
        return root
    if css and css in getattr(root, 'className', '').split():
        return root
    children = getattr(root, 'children', [])
    for child in children if isinstance(children, (list, tuple)) else [children]:
        found = find(child, id=id, css=css)
        if found is not None:
            return found
    return None


def floating_layout(layout):
    """Retoma os painéis sobre o mapa, preservando a lista e os cards atuais."""
    get = lambda **kw: find(layout, **kw)
    overview = get(id='line-overview')
    comparison = get(id='scene-chart')
    overview.children = [child for child in overview.children if child is not comparison]
    overview.children.append(html.Section(comparison, className='panel floating-line-list'))
    sources = get(css='line-sources')
    source_heading = sources.children[0]
    source_heading.children[1].children = 'Linhas encontradas'
    source_heading.className += ' source-card-heading'
    source_heading.children.extend([
        html.Button('?', type='button', className='source-card-info',
                    **{'aria-label':'Sobre as linhas encontradas', 'aria-describedby':'source-card-tooltip'}),
        html.Div(explanation(
                 'Reúne as linhas encontradas no KML ou no modelo dentro dos filtros atuais.',
                 [('Linha ID (linha_id)', 'Código que identifica uma linha. O total de linhas distintas conta cada código uma única vez, mesmo que tenha vários traçados.'),
                  ('Só KML / Só modelo', 'Linhas encontradas exclusivamente naquela fonte.'),
                  ('Nos dois', 'Linhas presentes nas duas fontes. Elas entram no total de cada fonte, mas só uma vez no total geral.')],
                 example='Se houver 3 linhas só no KML, 2 nas duas fontes e 4 só no modelo, o total será 9 linhas distintas. KML terá 5 e modelo terá 6.',
                 action=FILTER_ACTION),
                 id='source-card-tooltip', className='source-card-tooltip', role='tooltip'),
    ])
    source_total = get(css='venn-total')
    source_total.children[1].children = 'totais'
    source_total.children[1].className = 'source-total-label'
    source_help = [get(css='source-totals'), get(css='venn-help')]
    sources.children = [child for child in sources.children if all(child is not note for note in source_help)]
    sources.children.insert(sources.children.index(source_total) + 1,
                            html.Div(className='source-total-divider', **{'aria-hidden':'true'}))
    bank = get(css='bank-registration')
    bank_note = get(css='bank-gap-note')
    bank_heading = bank.children[0]
    bank_heading.className += ' source-card-heading'
    bank_heading.children.extend([
        html.Button('?', type='button', className='source-card-info',
                    **{'aria-label':'Sobre o cadastro de sentidos no banco', 'aria-describedby':'bank-card-tooltip'}),
        html.Div(explanation(
                 'Verifica quais sentidos estão cadastrados para as linhas do banco dentro deste filtro.',
                 [('Banco', 'Tabela de referência recebida com os códigos das linhas e seus sentidos cadastrados. Não é a quantidade de desenhos no mapa.'),
                  ('Sem ida / Sem volta', 'Linhas do banco sem aquele sentido cadastrado.'),
                  ('Sem nenhum', 'Linhas sem ida e sem volta. Já estão incluídas nos outros dois indicadores; não some os três valores.')],
                 example='Uma linha que tem ida cadastrada, mas não tem volta, conta apenas em “Sem volta”. Se não tiver nenhum sentido, conta nos três indicadores.',
                 action=FILTER_ACTION),
                 id='bank-card-tooltip', className='source-card-tooltip', role='tooltip'),
    ])
    bank.children = [child for child in bank.children if child is not bank_note]
    sense_card = get(css='sense-overview')
    sense_note = find(sense_card, css='muted')
    sense_card.children = [child for child in sense_card.children if child is not sense_note]
    sense_heading = sense_card.children[0]
    sense_heading.children[1].children = 'Cobertura de sentidos'
    sense_heading.className += ' source-card-heading'
    sense_heading.children.extend([
        html.Button('?', type='button', className='source-card-info',
                    **{'aria-label':'Sobre a cobertura de sentidos', 'aria-describedby':'sense-card-tooltip'}),
        html.Div(explanation(
                 'Compara separadamente a ida e a volta cadastradas no banco com os sentidos encontrados nas fontes.',
                 [('No banco', 'Quantidade de linhas que têm aquele sentido cadastrado. É a referência para a porcentagem.'),
                  ('Só KML / KML e modelo / Só modelo', 'Fontes em que o sentido foi encontrado. Cada linha conta uma vez na barra; os totais por fonte incluem o grupo compartilhado.'),
                  ('Faltam', 'Sentidos cadastrados no banco que ainda não foram encontrados em nenhuma das duas fontes.')],
                 example='Se 10 linhas têm ida no banco e encontramos 7 delas em pelo menos uma fonte, a cobertura da ida é 7 de 10 (70%) e faltam 3.',
                 action='Clique em uma cor da barra para filtrar aquele sentido e grupo. Clique novamente para remover o filtro.'),
                 id='sense-card-tooltip', className='source-card-tooltip', role='tooltip'),
    ])
    get(id='close-detail').children = 'Voltar à análise'
    left = get(css='scene-left')
    active_heading = next(child for child in left.children
                          if 'scene-section-title' in getattr(child, 'className', '').split())
    active_heading.className += ' source-card-heading'
    active_heading.children.extend([
        html.Button('?', type='button', className='source-card-info',
                    **{'aria-label':'Sobre a comparação com a lista de ativas', 'aria-describedby':'active-card-tooltip'}),
        html.Div(explanation(
                 'Compara as linhas encontradas nas fontes com a tabela de linhas ativas recebida. Cada Linha ID conta uma vez.',
                 [('Total de linhas ativas', 'Linhas presentes na lista de ativas dentro deste filtro.'),
                  ('Encontradas / Não encontradas', 'Ativas presentes no KML ou no modelo, ou ainda ausentes das duas fontes.'),
                  ('Fora da tabela de ativas', 'Linhas encontradas nas fontes que não aparecem na lista recebida. Essa ausência, sozinha, não comprova que estejam inativas.')],
                 example='Se a lista tem 20 linhas e 16 foram encontradas, faltam 4 ativas. Uma linha encontrada fora da lista aparece no quarto indicador.',
                 action=FILTER_ACTION),
                 id='active-card-tooltip', className='source-card-tooltip', role='tooltip'),
    ])
    active_metrics = get(css='line-stats')
    active_index = left.children.index(active_heading)
    left.children = [child for child in left.children if child is not active_heading and child is not active_metrics]
    left.children.insert(active_index, html.Section([active_heading, active_metrics],
        className='panel active-registration', **{'aria-label':'Comparação com a lista de ativas'}))
    return scene_chrome(layout)


def scene_chrome(layout, page='lines'):
    """Navegação, busca e controles comuns ao padrão aprovado da aba Linhas."""
    get = lambda **kw: find(layout, **kw)
    topbar = get(css='topbar')
    search = get(css='scene-search')
    filter_toggle, reset = get(id='filter-toggle'), get(id='line-reset')
    badge = get(css='scene-demo')
    search.children = search.children[:2]
    search.className += ' floating-filter-search'
    search.children[0].className = 'floating-search-label'
    if page == 'lines':
        search.children[0].children = 'Buscar linha, cidade ou operadora'
    filters = get(id='filter-panel')
    filters.children[1:1] = [search, get(id='filter-summary')]
    theme = get(id='map-theme')
    get(css='scene-dock').className += ' integrated-dock'
    toolbar = get(css='scene-toolbar')
    layout.children[layout.children.index(topbar)] = navigation_rail(filter_toggle, reset, badge, page)
    get(css='scene-dock-actions').children.insert(0, html.Div(
        theme, className='dock-map-theme', role='group', **{'aria-label':'Tema do mapa'}))
    layout.children.remove(toolbar)
    layout.children.extend([
        html.Div([
            html.Div(className='panel-scroll-edge panel-scroll-edge--start'),
            html.Div(className='panel-scroll-edge panel-scroll-edge--end'),
        ], className='panel-scroll-effects panel-scroll-effects--'+side, **{'aria-hidden':'true'})
        for side in ['left', 'right']
    ])
    layout.className += ' restored-layout sidenav-layout'
    return layout


def navigation_rail(filter_toggle, reset, badge, page='lines'):
    if getattr(badge,'children',None)=='Dados reais':
        badge.children=[html.Span('Data dos dados'),html.Br(),
                        html.Time('03/11/2026',dateTime='2026-11-03')]
    active_icon = {'lines':'map', 'kml':'layers', 'model':'route', 'routes':'grid'}[page]
    filter_toggle.children = [html.Img(src='/assets/central-filter.svg', alt=''), html.Span('Filtros')]
    filter_toggle.className = 'central-rail-link central-rail-filter'
    filter_toggle.title = 'Abrir filtros de análise'
    reset.children = [html.Img(src='/assets/central-reset.svg', alt=''), html.Span('Limpar')]
    reset.className = 'central-rail-link'
    return html.Aside([
        html.Div([html.Strong('R', className='central-brand-mark'), html.Span('ROTAS')], className='central-rail-brand'),
        html.Nav([
            html.A([html.Img(src='/assets/central-'+icon+'.svg', alt=''), html.Span(label)], href=href,
                   className='central-rail-link'+(' active' if icon==active_icon else ''),
                   **({'aria-current':'page'} if icon==active_icon else {}))
            for icon, label, href in [('map','Linhas','/'), ('layers','KML','/kml/'),
                                      ('route','Modelo','/modelo/'), ('grid','Rotas totais','/rotas/')]
        ], **{'aria-label':'Páginas do dashboard'}),
        html.Div([filter_toggle, reset], className='central-rail-tools', **{'aria-label':'Filtros de análise'}),
        badge,
    ], className='central-rail')


def central_layout(layout):
    """Move componentes únicos para o arranjo da Central de rotas."""
    get = lambda **kw: find(layout, **kw)
    search = get(css='scene-search')
    search.children[1].placeholder = 'Linha, cidade ou operadora'
    badge = get(css='scene-demo')
    filter_toggle, reset = get(id='filter-toggle'), get(id='line-reset')
    filter_toggle.children = [html.Img(src='/assets/central-filter.svg', alt=''), html.Span('Filtros')]
    filter_toggle.className = 'central-rail-link central-rail-filter'
    filter_toggle.title = 'Abrir filtros de análise'
    reset.children = [html.Img(src='/assets/central-reset.svg', alt=''), html.Span('Limpar')]
    reset.className = 'central-rail-link'
    search.children = search.children[:2]
    sources = get(css='line-sources')
    get(css='source-venn-art').src = '/assets/66-central-venn.svg'
    sources.children[0].children[1].children = 'Linhas encontradas'
    sources.children[1].children[1].children = 'linhas distintas'
    analysis = get(css='direction-analysis')
    analysis.children[1].children[0].children[1].children = 'Cobertura de sentidos'
    coverage = analysis.children[1]
    coverage.children[2].children[-1].children[-1] = 'Falta encontrar'
    coverage_note = coverage.children[-1]
    coverage.children[-1] = html.Details([html.Summary('Como comparamos'),coverage_note],className='central-help')
    # Explicações continuam disponíveis, mas deixam o resumo mais compacto.
    source_help = [get(css='source-totals'), get(css='venn-help')]
    sources.children = [c for c in sources.children if c not in source_help]
    sources.children.append(html.Details([html.Summary('Como contamos'), *source_help], className='central-help'))
    bank = get(css='bank-registration')
    bank_note = get(css='bank-gap-note')
    bank.children = [c for c in bank.children if c is not bank_note]
    bank.children.append(html.Details([html.Summary('Sobre o cadastro'), bank_note], className='central-help'))
    inspection = get(id='line-inspection')
    inspection.style = {}
    inspection.children[0].children[0].children = 'Resumo da linha'
    inspection.children[0].children[1].children = 'Limpar seleção'
    table = get(id='table-drawer')
    # A exportação ganha acesso direto no rodapé, com o mesmo callback.
    export = get(id='export-lines')
    export.children = 'Exportar CSV'
    table.children[0].children[1].children = table.children[0].children[1].children[1:]
    theme = get(id='map-theme')
    map_scene = get(css='scene-map')
    fit, tilt, expand, settings = [get(id=key) for key in ['fit-map', 'toggle-3d', 'expand-map']] + [get(css='scene-settings')]
    fit.children, fit.title = 'Enquadrar região', 'Enquadrar todo o estado de região ilustrativa'
    settings.children[0].children = 'Camadas'
    map_scene.children += [
        html.Div(theme, className='central-map-theme'),
        html.Div([html.Span('região ilustrativa em relevo',id='view-label',className='sr-only'),
                  get(id='dock-legend'), get(id='map-count')], className='central-map-caption'),
        html.Div([fit, tilt, expand, settings], className='central-map-actions'),
    ]
    stores = [c for c in layout.children if isinstance(c, (dcc.Store, dcc.Download))]
    layout.children = [*stores,
        html.Aside([
            html.Div([html.Strong('R', className='central-brand-mark'), html.Span('ROTAS')], className='central-rail-brand'),
            html.Nav([
                html.A([html.Img(src='/assets/central-'+icon+'.svg', alt=''), html.Span(label)], href=href,
                       className='central-rail-link'+(' active' if icon=='map' else ''),
                       **({'aria-current':'page'} if icon=='map' else {}))
                for icon, label, href in [('map','Linhas','/'), ('layers','KML','/kml/'),
                                          ('route','Modelo','/modelo/'), ('grid','Rotas totais','/rotas/')]
            ], **{'aria-label':'Páginas do dashboard'}),
            html.Div([filter_toggle, reset], className='central-rail-tools', **{'aria-label':'Filtros de análise'}),
            badge,
        ], className='central-rail'),
        html.Aside([
            html.Div([html.H1('Linhas'), html.Span('—', id='central-line-count')], className='central-list-heading'),
            search,
            get(id='filter-summary'),
            html.Div([html.Span('Linha'), html.Span('Ida'), html.Span('Volta')], className='central-list-columns'),
            html.Div(id='line-browser', className='central-line-browser', **{'aria-label':'Selecionar linha'}),
            html.Details([html.Summary('Comparar todos os sentidos'), get(id='scene-chart')], className='central-matrix'),
        ], className='central-list'),
        html.Main([get(css='line-stats'), map_scene, inspection], className='central-main'),
        html.Aside(html.Div([sources, analysis], id='line-overview'), className='central-analysis',
                   **{'aria-label':'Análise das linhas e sentidos'}),
        html.Footer([
            html.Div([html.Img(src='/assets/central-grid.svg', alt=''), html.Strong('Tabela geral de linhas')], className='central-table-title'),
            html.Div([export, get(id='table-toggle')], className='central-footer-actions'),
        ], className='scene-dock central-footer panel'),
        get(id='filter-panel'), table,
    ]
    layout.className += ' central-layout'
    return layout


def direction_badges(row, direction):
    sense = row['linha_id']+'-'+direction
    sources = [source for source in ('KML','MODELO') if sense in row['source_senses'][source]]
    expected = sense in row['expected']
    missing = expected and not sources
    children = [html.Span('KML' if source=='KML' else 'Modelo', className='central-source '+source.lower()) for source in sources]
    if not children:
        children = [html.Span('Falta' if expected else '—', className='central-source empty')]
    label = ('Ida' if direction=='I' else 'Volta')+': '+(' e '.join(sources) if sources else 'cadastrada no banco, ainda não encontrada' if expected else 'sem cadastro')
    return html.Span(children, className='central-direction'+(' missing' if missing else ''), title=label, **{'aria-label':label})


def line_list(rows, selected):
    if not rows:
        return html.P('Nenhuma linha neste filtro. Use Limpar para voltar.', className='central-empty')
    return [html.Button([
        html.Span([html.I(className='central-active-dot'+(' on' if row['active'] else '')),
                   html.Strong(row['linha_id'])], className='central-line-id'),
        html.Span([direction_badges(row,'I'), direction_badges(row,'V')],
                  className='central-row-directions'+(' pending' if any(row['source_unidentified'].values()) else ''),
                  title='Há feição sem sentido identificado' if any(row['source_unidentified'].values()) else ''),
        html.Span(row['nome'], className='central-line-route'),
    ], id={'type':'choose-line','line':row['linha_id']}, n_clicks=0,
       className='central-line-row'+(' selected' if selected==row['linha_id'] else ''),
       **{'aria-pressed':str(selected==row['linha_id']).lower(), 'aria-label':'Selecionar '+row['linha_id']+' · '+row['nome']}) for row in rows]


def line_detail(row):
    if row is None:
        return html.Div([
            html.Img(src='/assets/central-route.svg', alt=''),
            html.Div([html.H3('Explore uma linha'), html.P('Selecione uma linha na lista ou no mapa para comparar ida, volta e registros das fontes.')]),
            html.Span('Shift + arraste para girar o mapa', className='central-map-tip'),
        ], className='central-detail-empty')
    directions = []
    for key, label in [('I','Ida'), ('V','Volta')]:
        sense = row['linha_id']+'-'+key
        present = [s for s in ('KML','MODELO') if sense in row['source_senses'][s]]
        expected = sense in row['expected']
        state = 'Identificada' if present else 'Falta encontrar' if expected else 'Sem cadastro'
        directions.append(html.Section([
            html.Div([html.H3(label), direction_badges(row,key)], className='central-direction-title'),
            html.Dl([
                html.Div([html.Dt('No banco'), html.Dd('Cadastrada' if expected else 'Não cadastrada')]),
                html.Div([html.Dt('Nas fontes'), html.Dd(state, className='found' if present else 'missing' if expected else '')]),
            ]),
        ], className='central-detail-direction'))
    unknown = sum(len(items) for items in row['source_unidentified'].values())
    metadata = row.get('metadata',{})
    return html.Div([
        html.Div([html.Strong(row['linha_id']), html.Span(row['nome'], title=row['nome']),
                  html.Small('Na lista de ativas' if row['active'] else 'Fora da lista de ativas', className='central-line-status')], className='central-detail-identity'),
        html.Div([*directions, html.Section([
            html.H3('Registros da linha'),
            html.Div([html.Span([html.I(className='central-key kml'), 'KML']), html.Strong(str(row['source_counts']['KML']))]),
            html.Div([html.Span([html.I(className='central-key modelo'), 'Modelo']), html.Strong(str(row['source_counts']['MODELO']))]),
            html.P(f'{unknown} sem sentido identificado', className='central-unknown'+(' has-unknown' if unknown else '')),
        ], className='central-feature-counts')], className='central-detail-grid'),
        html.Div([html.Span(metadata.get('operadora') or 'Operadora não informada'),
                  html.Span(metadata.get('operacao') or 'Operação não informada'),
                  html.Span(f"{len(row['drawable_ids'])} feições com desenho")], className='central-detail-meta'),
    ], className='central-detail-content')
