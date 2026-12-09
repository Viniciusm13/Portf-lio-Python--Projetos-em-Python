"""Apresentação compartilhada das análises KML, Modelo e Rotas totais.

Reorganiza os componentes existentes, sem substituir seus IDs ou métricas.
"""
from dash import html
from .central_layout import find, scene_chrome
from .help_content import explanation


HELP = {
    'kml': (
        explanation('Conta linhas distintas e feições do KML. Linha ID é o código da linha; feição é cada desenho associado a ele.',
                    example='Uma Linha ID com três desenhos representa 1 linha distinta e 3 feições.'),
        explanation('Compara as linhas do KML com a lista de ativas e com a presença no modelo. Estar fora da lista recebida não comprova inatividade.',
                    example='Uma linha desenhada no KML e no modelo conta uma vez no grupo compartilhado, mesmo que tenha várias feições.'),
        explanation('Mostra os sentidos disponíveis nos dados recebidos. Sem sentido identificado significa que não há informação de ida ou volta para aquele desenho; não se deduz o sentido pela geometria.',
                    example='Um desenho KML sem linha_sentido informado permanece sem sentido identificado, mesmo que a linha tenha ida cadastrada no banco.')),
    'model': (
        explanation('Conta as linhas com desenho no modelo e as feições que compõem esses desenhos. Cada Linha ID conta uma vez no total de linhas.',
                    example='Dois desenhos do modelo com a mesma Linha ID contam como 1 linha e 2 feições.'),
        explanation('Compara as linhas do modelo com a lista de ativas e com a presença de desenhos no KML. Estar fora da lista recebida não comprova inatividade.',
                    example='Uma linha pode estar desenhada no modelo, cadastrada no banco e ausente da lista de ativas: são verificações independentes.'),
        explanation('Divide os desenhos do modelo pelos sentidos identificados nos dados recebidos. Sem sentido significa ausência dessa informação, não ausência de desenho.',
                    example='Uma feição com linha_sentido terminado em I entra em Ida; outra com V entra em Volta.')),
    'routes': (
        explanation('Reúne os desenhos do KML e do modelo. Cada feição é preservada; cada Linha ID conta uma vez no total de linhas distintas.',
                    example='Uma linha com 2 feições KML e 1 do modelo representa 1 linha distinta e 3 feições totais.'),
        explanation('Agrupa as linhas em só KML, KML e modelo ou só modelo. A presença usa as fontes recebidas completas e os valores acompanham os filtros.',
                    example='Se uma Linha ID aparece nas duas fontes, ela entra uma única vez no grupo KML e modelo.'),
        explanation('Conta os desenhos por sentido informado em linha_sentido: ida, volta ou sem sentido identificado. A geometria não é usada para adivinhar o sentido.',
                    example='Um desenho de ida do KML e outro de ida do modelo são 2 feições de ida, mesmo pertencendo à mesma linha.')),
}


def add_card_help(heading, description, tooltip_id):
    if isinstance(description, str):
        description = explanation(description)
    heading.className += ' source-card-heading'
    heading.children.extend([
        html.Button('?', type='button', className='source-card-info',
                    **{'aria-label':'Sobre '+str(heading.children[1].children).lower(),
                       'aria-describedby':tooltip_id}),
        html.Div(description, id=tooltip_id, className='source-card-tooltip', role='tooltip'),
    ])


def analysis_layout(layout, page):
    """Duas colunas de cards, com a mesma moldura e hierarquia da primeira aba."""
    get = lambda **kw: find(layout, **kw)
    left, overview = get(css='scene-left'), get(id='line-overview')
    sources, senses = overview.children
    metrics = get(css='line-stats')
    # A primeira seção de título da página pertence aos indicadores da esquerda.
    heading = next(child for child in left.children
                   if 'scene-section-title' in getattr(child, 'className', '').split())
    chart = get(id='scene-chart')
    notes = [HELP[page][0], get(id='map-absence')]
    add_card_help(heading, notes, page+'-metrics-info')
    metric_card = html.Section([heading, metrics], className='panel active-registration')
    for card, description, name in [(sources, HELP[page][1], 'sources'), (senses, HELP[page][2], 'senses')]:
        add_card_help(card.children[0], description, page+'-'+name+'-info')
        card.children = [child for child in card.children
                         if not (isinstance(child, html.P) and not getattr(child, 'id', None))]
    # Mantém o indicador de feições sem linha, exclusivo de Rotas totais.
    if page == 'routes':
        sources.children.append(get(id='totals-unassigned'))
        extra_filters = get(css='totals-extra-filters')
        settings = get(css='scene-settings-panel')
        settings.children.remove(extra_filters)
        get(id='filter-panel').children.insert(-1, extra_filters)
    left.children = [sources, metric_card]
    overview.children = [senses, chart]
    get(id='close-detail').children = 'Voltar à análise'
    drawer = get(id='table-drawer')
    scroll = find(drawer, css='table-scroll')
    scroll.children = [child for child in scroll.children
                       if 'line-table-note' not in getattr(child, 'className', '').split()]
    layout.className += ' analysis-layout'
    return scene_chrome(layout, page)


def compact_table_options(columns):
    """Mesma densidade, cabeçalho e contraste da tabela geral de Linhas."""
    numeric = {'feicoes', 'sem_sentido', 'km'}
    widths = {'linha_id':110, 'feicao':160, 'nome':260, 'arquivo':235,
              'linha_sentido':155, 'sentidos':180, 'operacao':125, 'fonte':108,
              'sem_sentido':130, 'feicoes':90, 'km':115}
    ordered = sorted(columns, key=lambda pair: pair[0] != 'linha_id')
    return dict(
        columns=[{'id':key, 'name':'Linha ID' if key=='linha_id' else label,
                  'type':'numeric' if key in numeric else 'text'} for key,label in ordered],
        filter_action='custom', filter_query='',
        filter_options={'case':'insensitive', 'placeholder_text':'Filtrar…'},
        style_filter={'backgroundColor':'#0d2434','color':'#d4e9f7','borderBottom':'1px solid #396078','padding':'6px'},
        tooltip_duration=None,
        style_table={'overflowX':'auto','overflowY':'auto','width':'100%','height':'auto','maxHeight':'none'},
        style_cell={'backgroundColor':'#102332','color':'#d4e1e9','border':'none','borderBottom':'1px solid rgba(69,135,189,.15)',
                    'padding':'8px 10px','fontFamily':'Barlow, Helvetica Neue, Arial, sans-serif','fontSize':14,'textAlign':'left',
                    'width':130,'minWidth':130,'maxWidth':130,'whiteSpace':'nowrap','overflow':'hidden','textOverflow':'ellipsis'},
        style_header={'backgroundColor':'#163449','color':'#c0dcec','fontWeight':'500','fontSize':13,'borderBottom':'1px solid #315269'},
        style_cell_conditional=[{'if':{'column_id':key},'width':width,'minWidth':width,'maxWidth':width} for key,width in widths.items()]+
            [{'if':{'column_id':key},'textAlign':'center'} for key in numeric]+
            [{'if':{'column_id':'linha_id'},'fontWeight':600,'color':'#8dd3ff','fontFamily':'IBM Plex Mono, ui-monospace, monospace','fontSize':13}])
