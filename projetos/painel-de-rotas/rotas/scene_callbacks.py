"""Comportamentos comuns dos painéis e da tabela das páginas de análise."""
from dash import Input, Output, State, ctx
from dash.exceptions import PreventUpdate


def register_scene_callbacks(app):
    @app.callback(Output('filter-panel','hidden'),Output('filter-toggle','aria-expanded'),Input('filter-toggle','n_clicks'),Input('filter-close','n_clicks'),State('filter-panel','hidden'),prevent_initial_call=True)
    def toggle_filters(toggle,close,hidden):
        hidden=True if ctx.triggered_id=='filter-close' else not hidden
        return hidden,str(not hidden).lower()

    @app.callback(Output('table-drawer','hidden'),Output('table-toggle','aria-expanded'),Output('table-toggle-label','children'),Input('table-toggle','n_clicks'),Input('table-close','n_clicks'),Input('selected','data'),State('table-drawer','hidden'),prevent_initial_call=True)
    def toggle_table(toggle,close,selected,hidden):
        if ctx.triggered_id=='table-toggle': hidden=not hidden
        elif ctx.triggered_id=='table-close' or selected: hidden=True
        return hidden,str(not hidden).lower(),'Ver tabela' if hidden else 'Recolher tabela'

    @app.callback(Output('table-drawer','className'),Output('table-expand','children'),Input('table-expand','n_clicks'))
    def table_size(clicks):
        expanded=bool((clicks or 0)%2)
        return 'table-panel panel table-drawer'+(' table-large' if expanded else ''),'Reduzir tabela' if expanded else 'Expandir tabela'

    @app.callback(Output('line-table','selected_row_ids'),Output('line-table','selected_rows'),
                  Input('table-clear-selection','n_clicks'),Input('line-table','data'),
                  State('line-table','selected_row_ids'),State('line-table','selected_rows'),prevent_initial_call=True)
    def table_marks(clear,rows,selected_ids,selected_rows):
        selected_ids=selected_ids or []
        selected_rows=selected_rows or []
        if ctx.triggered_id=='table-clear-selection':
            if not selected_ids and not selected_rows:raise PreventUpdate
            return [],[]
        available={row['id']:index for index,row in enumerate(rows or [])}
        kept=[key for key in selected_ids if key in available]
        positions=[available[key] for key in kept]
        if kept==selected_ids and positions==selected_rows:raise PreventUpdate
        return kept,positions
