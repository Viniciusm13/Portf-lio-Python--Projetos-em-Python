"""Elementos de navegação compartilhados entre as páginas."""
from dash import html


def navigation(page):
    return html.Header([
        html.Div([html.Div('R',className='brand-mark'),html.Div([html.Strong('ROTAS'),html.Span('Inteligência de rotas')])],className='brand'),
        html.Nav([
            html.A('Linhas',href='/',className='nav-link'+(' active' if page=='lines' else ''),
                   **({'aria-current':'page'} if page=='lines' else {})),
            html.A('KML',href='/kml/',className='nav-link'+(' active' if page=='kml' else ''),
                   **({'aria-current':'page'} if page=='kml' else {})),
            html.A('Modelo',href='/modelo/',className='nav-link'+(' active' if page=='model' else ''),
                   **({'aria-current':'page'} if page=='model' else {})),
            html.A('Rotas totais',href='/rotas/',className='nav-link'+(' active' if page=='routes' else ''),
                   **({'aria-current':'page'} if page=='routes' else {}))],**{'aria-label':'Páginas do dashboard'}),
        html.Div([html.I(className='status-dot'),html.Span('Visualização local')],className='connection')],className='topbar')
