"""Filtros locais e seleção da tabela com o comportamento da aba Linhas."""
from dash import html, dcc, Input, Output, ctx, no_update
from dash.exceptions import PreventUpdate
from .central_layout import find
from .scene_presentation import compact_table_options
from .table_filters import filter_table_rows
from .lazy_table import TableDataRepository, reference_count


def register_analysis_table(app, load_rows, export_buttons=('export-lines',)):
    table = find(app.layout, id='line-table')
    columns = [(column['id'], column['name']) for column in table.columns]
    for key, value in compact_table_options(columns).items():
        setattr(table, key, value)
    app.layout.children.append(dcc.Store(id='line-table-source', data=[]))
    repository=TableDataRepository(load_rows)
    app._table_repository=repository
    find(app.layout, id='table-drawer').children.insert(1, html.Div([
        html.Div([html.Strong('Filtrar por coluna'),
                  html.Span('Digite para conter · = igual · != diferente · > maior · < menor'),
                  html.Span(id='table-filter-count', role='status')], className='table-filter-description'),
        html.Button('Limpar filtros da tabela', id='table-clear-filters', className='button quiet', type='button'),
    ], className='table-filter-toolbar'))

    @app.callback(Output('line-table','data'), Output('line-table','tooltip_data'),
                  Input('line-table-source','data'), Input('line-table','derived_filter_query_structure'), Input('line-table','filter_query'),Input('table-drawer','hidden'),
                  running=[(Output(key,'disabled'),True,False) for key in export_buttons])
    def filter_columns(reference, expression, query, hidden):
        if hidden: raise PreventUpdate
        filtered = filter_table_rows(repository.resolve(reference), expression, query or '')
        # Só textos cortados precisam repetir o conteúdo no tooltip; atributos curtos já estão visíveis.
        return filtered, [{key:{'value':str(row.get(key,'')), 'type':'text'} for key,_ in columns
                           if len(str(row.get(key,''))) > 32} for row in filtered]

    @app.callback(Output('table-filter-count','children'), Input('line-table','derived_virtual_row_ids'), Input('line-table-source','data'),Input('line-table','filter_query'))
    def count_rows(ids, rows, query):
        total = reference_count(rows)
        if ids==[] and total and not query:return 'Carregando tabela…'
        visible = total if ids is None else len(ids)
        return f'{visible} de {total} registros na tabela'+(' · Nenhum resultado para estes filtros' if visible==0 and total else '')

    @app.callback(Output('line-table','filter_query'), Input('table-clear-filters','n_clicks'), prevent_initial_call=True)
    def clear_filters(clicks):
        if not clicks: raise PreventUpdate
        return ''

    @app.callback(Output('line-table','page_current'), Output('line-table','active_cell'),
                  Input('line-table','data'), Input('close-detail','n_clicks'), Input('line-table','filter_query'), Input('table-toggle','n_clicks'))
    def reset_cell(rows, close, query, toggle):
        return (no_update if ctx.triggered_id=='table-toggle' else 0), None

    return repository


def table_selection(event, cell, rows, selected, *, feature_lookup=None, columns=('linha_id',), global_ids=None):
    visible = {row['id'] for row in (rows or [])}
    trigger = ctx.triggered[0]['prop_id']
    if ctx.triggered_id=='close-detail': return None
    if trigger=='line-table.data':
        if selected is not None and selected not in visible: return None
        raise PreventUpdate
    if ctx.triggered_id=='map-click' and event:
        if global_ids is not None:visible=set(global_ids)
        chosen = feature_lookup.get(event.get('id')) if feature_lookup is not None else event.get('id')
    elif trigger=='line-table.active_cell' and cell and cell.get('column_id') in columns:
        chosen = cell.get('row_id')
    else:
        raise PreventUpdate
    return chosen if chosen in visible else None


def export_table_rows(rows, ids, loaded_rows=None, values=None, expression=None, query='', selected_ids=None):
    def checked(result):
        selected=set(selected_ids or [])&{row['id'] for row in result}
        return [row for row in result if row['id'] in selected] if selected else result
    if loaded_rows is not None:
        expected=(filter_table_rows(values(rows),expression,query) if query else rows)
        eligible={row['id'] for row in expected}
        rows=[row for row in rows if row['id'] in eligible]
        # A closed table deliberately retains its old viewport. Never let its
        # stale derived IDs truncate a new recut during an asynchronous reopen.
        if ids is None or {row['id'] for row in loaded_rows}!=eligible:
            return checked(rows)
    if ids is None: return checked(rows)
    by_id = {row['id']:row for row in rows}
    return checked([by_id[key] for key in ids if key in by_id])
