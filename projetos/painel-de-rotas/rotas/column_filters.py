"""Filtros globais pelas mesmas colunas disponíveis em Ver tabela.

Os valores de apresentação são comparados sem reescrever os atributos originais.
"""
import math
import json
from dash import ALL, MATCH, Input, Output, State, dcc, html
from .central_layout import find
from .table_filters import normalized_text
from .help_content import column_help, analysis_filter_help

EMPTY_VALUE = '__ROTAS_EMPTY__'
LABELS = {'linha_id':'Linha ID', 'OBJECTID':'Código da feição', 'Name':'Nome da feição',
          'itinerario':'Itinerário', 'nome':'Nome da linha', 'operadora':'Operadora', 'cnpj':'CNPJ da operadora',
          'FONTE':'Fonte do traçado', 'fonte':'Fonte do traçado', 'sentido':'Sentido recebido',
          'linha_sentido':'Linha e sentido', 'Shape_Length':'Comprimento na base original',
          'razao_social':'Operadora — razão social', 'nome_fantasia':'Nome da operadora',
          'origem':'Origem da linha', 'destino':'Destino da linha',
          'ibge_municipio_origem':'Código IBGE da origem', 'cd_ibge_origem':'Código IBGE da origem',
          'ibge_municipio_destino':'Código IBGE do destino', 'cd_ibge_destino':'Código IBGE do destino',
          'operacao':'Tipo de operação', 'situacao_cadastral':'Situação cadastral informada',
          'KM_TAB':'Quilometragem informada', 'KM_GEOM':'Quilometragem do traçado',
          'DIFERENCA_PERCENTUAL_KM':'Diferença entre as quilometragens (%)',
          'COMPARACAO_KM':'Comparação das quilometragens', 'OBSERVACAO':'Observações',
          'ativa':'Presença na lista de ativas', 'banco':'Presença no banco',
          'situacao':'Situação informada', 'cadastro_fonte':'Origem dos dados cadastrais'}


def column_options(rows, key):
    unique = {}
    for row in rows:
        value = row.get(key)
        empty = value is None or str(value).strip() == ''
        token = EMPTY_VALUE if empty else str(value)
        label = 'Não preenchido' if empty else str(int(value)) if isinstance(value,float) and value.is_integer() else str(value)
        unique.setdefault(normalized_text(token), {'value':token,'label':label,'search':label+' '+normalized_text(label)})
    return sorted(unique.values(), key=lambda option:normalized_text(option['label']))


def filter_records(records, rules, values_by_id):
    """Interseção das condições; IDs e textos com zeros à esquerda são textuais."""
    rules = [r for r in (rules or []) if isinstance(r, dict) and r.get('column')
             and (bool(r.get('value')) if r.get('op')=='in' else
                  r.get('op') in ('empty', 'filled') or str(r.get('value', '')).strip())]
    if not rules:
        return records

    def matches(row, rule):
        value = row.get(rule['column'])
        term, op = rule.get('value', ''), rule.get('op', 'contains')
        if op == 'in':
            selected = {normalized_text(v) for v in (term if isinstance(term,list) else [term])}
            return (EMPTY_VALUE.casefold() in selected if value is None or str(value).strip()==''
                    else normalized_text(value) in selected)
        if op == 'empty': return value is None or str(value).strip() == ''
        if op == 'filled': return value is not None and str(value).strip() != ''
        left, right = normalized_text(value), normalized_text(term).strip()
        if op == 'contains': return right in left
        if op == 'starts': return left.startswith(right)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                left, right = float(value), float(str(term).replace(',', '.'))
                if not math.isfinite(right): return False
            except (TypeError, ValueError): return op == 'ne'
        comparisons = {'eq': lambda: left == right, 'ne': lambda: left != right,
                       'gt': lambda: left > right, 'ge': lambda: left >= right,
                       'lt': lambda: left < right, 'le': lambda: left <= right}
        return comparisons.get(op, lambda: False)()

    return [r for r in records if all(matches(values_by_id.get(r['id'], {}), rule) for rule in rules)]


def register_column_filters(app, rows):
    """Monta a lista completa uma vez e envia só as condições ativas ao servidor."""
    columns = find(app.layout, id='line-table').columns
    app.layout.children.append(dcc.Store(id='column-filters', data=[]))
    grid=find(app.layout, css='line-filter-grid')
    for field in grid.children:
        dropdown=find(field, css='filter-select')
        dropdown.searchable=True
        dropdown.options=[dict(option,search=str(option['label'])+' '+normalized_text(option['label'])) for option in dropdown.options]
        field.children.append(analysis_filter_help(dropdown.id,field.children[0].children,dropdown.options))
    search=find(app.layout,css='scene-search')
    search.children.append(analysis_filter_help('line-search','Busca geral'))
    choices={column['id']:column_options(rows,column['id']) for column in columns}
    fields = [html.Div([
            html.Label(LABELS.get(column['id'],column['name']), htmlFor=json.dumps({'type':'column-value', 'column':column['id']}, sort_keys=True, separators=(',',':'))),
            dcc.Dropdown(id={'type':'column-value', 'column':column['id']},
                options=choices[column['id']], value=[], multi=True,
                searchable=True, clearable=True, placeholder='Selecione ou digite para buscar…',
                maxHeight=280, className='filter-select column-choice'),
            column_help(column['id'],column['name'])
        ], className='filter-field column-filter-field') for column in columns]
    grid.children.extend(fields)
    panel=find(app.layout,id='filter-panel')
    panel.children.insert(-1,html.Button('Limpar todos os filtros', id='column-clear', className='button quiet', type='button'))
    app.clientside_callback('''function(values, ids) {
        return (ids || []).map((id,i) => ({column:id.column, op:'in', value:values[i] || []}))
          .filter(r => r.value.length);
    }''', Output('column-filters','data'),
        Input({'type':'column-value','column':ALL},'value'),
        State({'type':'column-value','column':ALL},'id'))

    @app.callback(Output({'type':'column-value','column':ALL},'value'),
                  Input('line-reset','n_clicks'), Input('column-clear','n_clicks'),
                  State({'type':'column-value','column':ALL},'id'), prevent_initial_call=True)
    def clear_columns(reset, clear, ids):
        return [[] for _ in ids]

    @app.callback(Output({'type':'column-value','column':MATCH},'options'),
                  Input({'type':'column-value','column':MATCH},'search_value'),
                  State({'type':'column-value','column':MATCH},'value'),
                  State({'type':'column-value','column':MATCH},'id'),prevent_initial_call=True)
    def search_options(query, selected, identifier):
        term=normalized_text(query).strip()
        selected=set(selected or [])
        # Keep selected labels available and make React Select's own search agree
        # with the accent/case-insensitive comparison, even for mixed accents.
        return [dict(option,search=(query or '')+' '+option['search'])
                for option in choices.get(identifier['column'],[])
                if not term or term in normalized_text(option['label']) or option['value'] in selected]


def rule_summary(rules):
    count = len(rules or [])
    return (' · 1 filtro de coluna' if count == 1 else f' · {count} filtros de coluna') if count else ''
