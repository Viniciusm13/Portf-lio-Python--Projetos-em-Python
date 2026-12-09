"""Tabela de consulta por linha: só a Linha ID abre a seleção no mapa."""
from dash import ALL, Input, Output, ctx, html
from dash.exceptions import PreventUpdate
from .kml import filter_inventory, identified_directions
from .table_filters import normalized_text
from .help_content import explanation

COLUMNS = [('linha_id', 'Linha ID'), ('I', 'Ida'), ('V', 'Volta'), ('none', 'Sem sentido'), ('all', 'Total')]
HELP = ('Quantidade de feições por Linha ID, conforme os filtros. Ida e Volta são os sentidos identificados; '
        'Sem sentido reúne desenhos sem essa informação. Total conta cada desenho uma vez. '
        'Exemplo ilustrativo: uma linha com 2 feições de ida e 1 sem sentido tem Total 3. '
        'Somente a Linha ID é clicável e abre seus desenhos no mapa.')


def feature_table_help(source_label='KML'):
    return explanation(
        f'Detalha quantas feições do {source_label} pertencem a cada Linha ID, conforme os filtros da aba.',
        [('Linha ID', 'Código da linha. Cada linha da tabela reúne os desenhos associados a esse código.'),
         ('Ida / Volta / Sem sentido', 'Quantidade de desenhos com cada sentido identificado ou sem informação de sentido.'),
         ('Total', 'Cada feição conta uma vez. Se um mesmo desenho estiver associado a dois sentidos, ele pode aparecer nas duas colunas, mas não é duplicado no Total.')],
        example='Uma linha com 2 desenhos de ida e 1 sem sentido mostra Ida 2, Volta 0, Sem sentido 1 e Total 3.',
        action='Role para ver mais linhas. Clique somente na Linha ID para enquadrar seus desenhos no mapa e abrir o resumo. Os demais valores são apenas para consulta.')


def feature_line_rows(records):
    grouped = {}
    for record in records:
        line = record['linha_id']
        row = grouped.setdefault(line, {'linha_id': line, 'I': 0, 'V': 0, 'none': 0, 'all': 0})
        senses = identified_directions(record)
        row['all'] += 1
        for sense in senses or {'none'}:
            row[sense] += 1
    return sorted(grouped.values(), key=lambda r: normalized_text(r['linha_id']))


def table_content(source_label='KML'):
    return [html.Div(html.Table([
        html.Colgroup([html.Col(className='kml-feature-col-'+key) for key, _ in COLUMNS]),
        html.Thead(html.Tr([html.Th(label, scope='col') for _, label in COLUMNS])),
        html.Tbody(id='kml-feature-body'),
    ], className='kml-feature-table', **{'aria-label':f'Quantidade de feições do {source_label} por linha e sentido'}),
        className='kml-feature-scroll', tabIndex=0, role='region', **{'aria-label':f'Linhas do {source_label} — role para ver mais'}),
        html.Div(id='kml-feature-range', className='kml-feature-footer', **{'aria-live':'polite'})]


def table_body(rows):
    body = []
    for row in rows:
        line = row['linha_id']
        cells = []
        for column, _ in COLUMNS:
            value = row[column]
            css = 'kml-feature-cell kml-feature-cell-'+column
            if column == 'linha_id':
                content=html.Button(line, id={'type':'kml-feature-line','line':line}, n_clicks=0,
                    type='button', className=css, title='Abrir linha no mapa',
                    **{'aria-label':'Selecionar '+line+' e abrir no mapa'})
            else:
                content=html.Span(str(value), className=css+(' is-zero' if value==0 else ''))
            cells.append(html.Td(content))
        body.append(html.Tr(cells))
    return body or [html.Tr(html.Td('Nenhuma linha encontrada.', colSpan=len(COLUMNS), className='kml-feature-empty'))]


def register_feature_table(app, records, filter_keys, filter_inputs, record_loader=None, data_inputs=(), column_filter=None):
    @app.callback(Output('map-click', 'data'),
        Input({'type':'kml-feature-line', 'line':ALL}, 'n_clicks'), prevent_initial_call=True)
    def choose_line(clicks):
        if not isinstance(ctx.triggered_id, dict) or not ctx.triggered[0].get('value'):
            raise PreventUpdate
        return {'line_id':ctx.triggered_id['line']}

    @app.callback(Output('kml-feature-body', 'children'), Output('kml-feature-range', 'children'), *filter_inputs, Input('column-filters','data'), *data_inputs)
    def render_table(search, *values):
        current=record_loader(values[-1]) if record_loader else records
        if record_loader: values=values[:-1]
        records_filtered=filter_inventory(current,search,**dict(zip(filter_keys,values[:-1])))
        if column_filter: records_filtered=column_filter(records_filtered,values[-1])
        rows=feature_line_rows(records_filtered)
        return table_body(rows), f'{len(rows)} linhas'
