"""Gráficos leves em HTML/CSS para os painéis laterais e helpers de exibição da tabela.

Nada aqui altera dados nem exportações: as funções só montam a apresentação.
"""
from dash import html
from html import escape
from math import cos, sin, pi
from urllib.parse import quote

# Cores com significado fixo, iguais no mapa, nas legendas e nos gráficos.
PALETTE = dict(kml='#2bcac0', model='#dda71f', both='#40c548', missing='#d22625',
               warn='#ef8a3a', grey='#8e9aa0', white='#e8eef2', other='#9b8cf0')

YES, NO = '✓ Sim', '✕ Não'


def panel(title, *children, note=None, meta=None, info=None):
    head = [html.I(className='section-beacon'), html.H2(title)]
    if meta:
        head.append(html.Span(meta, className='chart-meta'))
    heading = html.Div(head, className='scene-section-title')
    if info:
        from .scene_presentation import add_card_help
        add_card_help(heading, [info, html.P(note)] if note else info, 'chart-info-'+title.lower().replace(' ','-'))
        note = None
    body = [heading, *children]
    if note:
        body.append(html.P(note, className='chart-note'))
    return html.Section(body, className='panel chart-panel')


def bar_list(items):
    """Lista com rótulo, valor e barra fina proporcional ao maior valor."""
    top = max([value for _, value, _ in items] + [1])
    return html.Div([
        html.Div([html.Span(label, className='cb-label'), html.Strong(str(value), className='cb-value'),
                  html.Div(html.I(style={'width': f'{value / top * 100:.1f}%', 'background': color}), className='cb-track')],
                 className='cb-row') for label, value, color in items], className='chart-bars')


def stacked(items):
    """Barra única dividida proporcionalmente, com legenda."""
    return html.Div([
        html.Div([html.I(style={'flex': str(value), 'background': color}, title=f'{label}: {value}')
                  for label, value, color in items if value], className='cs-bar'),
        html.Div([html.Span([html.I(style={'background': color}), label, html.Strong(str(value))])
                  for label, value, color in items], className='cs-legend')], className='chart-stacked')


def donut(items, center, sub):
    """Anel fino com o total no centro e legenda ao lado."""
    total = sum(value for _, value, _ in items)
    stops, acc = [], 0
    for _, value, color in items:
        if not value:
            continue
        start = acc / total * 360
        acc += value
        stops.append(f'{color} {start:.2f}deg {acc / total * 360:.2f}deg')
    ring = f'conic-gradient({", ".join(stops)})' if stops else 'rgba(255,255,255,.08)'
    return html.Div([
        html.Div(html.Div([html.Strong(center), html.Small(sub)], className='cd-hole'), className='cd-ring', style={'--ring': ring}),
        html.Div([html.Span([html.I(style={'background': color}), label, html.Strong(str(value))])
                  for label, value, color in items], className='cs-legend cs-legend--col')], className='chart-donut')


def segmented_donut_image(items):
    """SVG proporcional, com setores separados, cantos suaves e sombra."""
    items = [(label, value, color) for label, value, color in items if value > 0]
    total = sum(value for _, value, _ in items)
    outer, inner = 104, 57

    def point(radius, angle):
        return f'{radius * sin(angle):.4f},{-radius * cos(angle):.4f}'

    def ring():
        return (f'M 0,-{outer} A {outer},{outer} 0 1 1 0,{outer} '
                f'A {outer},{outer} 0 1 1 0,-{outer} '
                f'M 0,-{inner} A {inner},{inner} 0 1 0 0,{inner} '
                f'A {inner},{inner} 0 1 0 0,-{inner} Z')

    pieces = []
    angle = 0
    for label, value, color in items:
        sweep = value / total * 2 * pi
        if len(items) == 1:
            path, dx, dy = ring(), 0, 0
        else:
            gap = min(pi / 18, sweep * .22)
            start, end = angle + gap / 2, angle + sweep - gap / 2
            corner = min(7, (end - start) * inner * .18)
            do, di = corner / outer, corner / inner
            path = (
                f'M {point(outer, start + do)} '
                f'A {outer},{outer} 0 {int(end-start-2*do > pi)} 1 {point(outer, end-do)} '
                f'Q {point(outer, end)} {point(outer-corner, end)} '
                f'L {point(inner+corner, end)} '
                f'Q {point(inner, end)} {point(inner, end-di)} '
                f'A {inner},{inner} 0 {int(end-start-2*di > pi)} 0 {point(inner, start+di)} '
                f'Q {point(inner, start)} {point(inner+corner, start)} '
                f'L {point(outer-corner, start)} '
                f'Q {point(outer, start)} {point(outer, start+do)} Z')
            dx, dy = 3 * sin(angle + sweep / 2), -3 * cos(angle + sweep / 2)
        percentage=f'{value/total*100:.1f}'.removesuffix('.0').replace('.',',')+'%'
        midpoint=0 if len(items)==1 else angle+sweep/2
        label_x=(outer+inner)/2*sin(midpoint)
        label_y=-(outer+inner)/2*cos(midpoint)
        # A very small sector keeps its precise percentage in the accessible title.
        label_markup=(f'<text x="{label_x:.4f}" y="{label_y:.4f}" text-anchor="middle" '
               'dominant-baseline="central" fill="#102c32" font-family="Barlow,Arial,sans-serif" '
               f'font-size="16" font-weight="600">{percentage}</text>') if value/total >= .08 else ''
        pieces.append(f'<g transform="translate({120+dx:.4f},{116+dy:.4f})" filter="url(#shadow)">'
                      f'<path d="{path}" fill="{escape(color, quote=True)}" fill-rule="evenodd">'
                      f'<title>{escape(label)}: {value} ({percentage})</title></path>{label_markup}</g>')
        angle += sweep
    if not items:
        pieces.append(f'<path transform="translate(120,116)" d="{ring()}" '
                      'fill="#88bcdf" fill-opacity=".12" fill-rule="evenodd"/>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240">'
           '<defs><filter id="shadow" x="-40%" y="-40%" width="190%" height="200%" '
           'color-interpolation-filters="sRGB">'
           '<feDropShadow dx="3" dy="7" stdDeviation="3" flood-color="#00060d" flood-opacity=".55"/>'
           '</filter></defs>' + ''.join(pieces) + '</svg>')
    return 'data:image/svg+xml;charset=utf-8,' + quote(svg, safe='')


def presence_matrix(rows, dataset_rows=None, *, selectable=False):
    """Line / outbound / inbound, each direction showing the two source badges."""
    if not rows:
        return html.P('Nenhuma linha neste recorte.', className='chart-note')
    def badge(source,present,title):
        return html.Span('KML' if source=='KML' else 'Modelo',
            className='pm-source-badge pm-'+('kml' if source=='KML' else 'mod')+(' is-found' if present else ' is-absent'),title=title)
    body=[]
    for row in rows:
        expected=set(row['expected'])
        sources={source:set(row['source_senses'][source]) for source in ('KML','MODELO')}
        unknown=row['source_unidentified']
        information=['Sem identificação: '+', '.join(f'{source}: {len(unknown[source])} feições' for source in ('KML','MODELO'))]
        raw=sorted({v['raw_sense'] for values in unknown.values() for v in values if v['raw_sense']})
        if raw:information.append('Informados na origem: '+', '.join(raw))
        extras=sorted((expected | sources['KML'] | sources['MODELO'])-{row['linha_id']+'-I',row['linha_id']+'-V'})
        if extras:information.append('Outros sentidos: '+', '.join(extras))
        unidentified_count=sum(len(values) for values in unknown.values())
        only_unidentified=bool(unidentified_count and not any(sources.values()))
        pending_sources=' · '.join(f"{len(unknown[source])} {'KML' if source=='KML' else 'Modelo'}"
                                 for source in ('KML','MODELO') if unknown[source])
        line_label = html.Code(row['linha_id'],className='pm-line-label',title=' · '.join(information))
        if selectable:
            line_label = html.Button(row['linha_id'], type='button', className='pm-line-label pm-line-select',
                id={'type':'choose-line','line':row['linha_id']}, n_clicks=0,
                title='Selecionar linha e abrir no mapa',
                **{'aria-label':'Selecionar '+row['linha_id']+' · '+row['nome']})
        cells=[line_label]
        direction_cells=[]
        for direction in ('I','V'):
            sense=row['linha_id']+'-'+direction
            wanted=sense in expected
            present={source:sense in sources[source] for source in ('KML','MODELO')}
            if not wanted and not any(present.values()):
                direction_cells.append(html.Span('—',className='pm-no-reference',title=sense+': sentido não cadastrado e não identificado nas fontes'))
                continue
            missing=wanted and not any(present.values())
            labels=[]
            for source in ('KML','MODELO'):
                title=f'{sense} · {source}: '+('identificado' if present[source] else 'não identificado')
                label=badge(source,present[source],title)
                # Data attributes describe exact matches; colours are presentation only.
                label=html.Span(label.children,className=label.className,title=title,
                    **{'aria-label':title,'data-source':source,'data-sense':sense,'data-present':str(present[source]).lower()})
                labels.append(label)
            direction_cells.append(html.Div(labels,className='pm-direction-group'+(' is-missing' if missing else ''),
                title='Cadastrado no banco; ainda não identificado em nenhuma fonte' if missing else sense))
        group_options={}
        if unidentified_count:
            pending_title=f"{unidentified_count} {'traçado sem sentido identificado' if unidentified_count==1 else 'traçados sem sentido identificado'} · {pending_sources}"
            group_options={'title':pending_title,'tabIndex':0,'role':'group',
                'aria-label':pending_title,'data-unidentified-count':str(unidentified_count),
                'data-only-unidentified':str(only_unidentified).lower()}
        cells.append(html.Div(direction_cells,className='pm-directions'+(' has-pending' if unidentified_count else ''),
                              **group_options))
        body.append(html.Div(cells,className='pm-row',**{'data-line':row['linha_id'],
            'data-kml-unidentified':str(len(unknown['KML'])),'data-model-unidentified':str(len(unknown['MODELO']))}))
    head=html.Div([html.Span('Linha'),html.Span('Ida'),html.Span('Volta')],className='pm-row pm-head')
    legend=html.Details([html.Summary('Como ler a tabela'),html.Div([
        html.Div([badge('KML',True,'Encontrado no KML'),html.Span('encontrado no KML')]),
        html.Div([badge('MODELO',True,'Encontrado no Modelo'),html.Span('encontrado no modelo')]),
        html.Div([badge('KML',False,'Não encontrado'),html.Span('apagado: não encontrado')]),
        html.Div([html.I(className='pm-missing-example'),html.Span('borda vermelha: previsto no banco e ausente nas duas fontes')]),
        html.Div([html.I(className='pm-pending-example'),html.Span('laranja: traçado encontrado, mas o sentido ainda não foi identificado')]),
        html.Div([html.Span('—',className='pm-no-reference'),html.Span('sentido não cadastrado e não encontrado nas fontes')]),
        html.Div([html.Strong('Exemplo ilustrativo'),html.Span('Se a ida de uma linha aparece no KML, o selo KML fica aceso em Ida. Se a volta está cadastrada no banco, mas não aparece em nenhuma fonte, Volta recebe borda vermelha. Uma borda laranja envolvendo os dois sentidos avisa que há desenho dessa linha sem sentido identificado; não significa que seja ida e volta.')],className='pm-guide-example')],className='pm-reading-guide')],className='pm-help')
    return html.Div([legend,head,html.Div(body,className='pm-body')],className='presence-matrix pm-direction-columns')


def display_rows(rows, columns):
    """Cópia das linhas da tabela com ✓/✕ nas colunas Sim/Não. Exportações usam as linhas originais."""
    out = []
    for row in rows:
        shown = dict(row)
        for column in columns:
            if shown.get(column) == 'Sim':
                shown[column] = YES
            elif shown.get(column) == 'Não':
                shown[column] = NO
        out.append(shown)
    return out


def yes_no_styles(columns):
    styles = []
    for column in columns:
        styles.append({'if': {'filter_query': '{%s} = "%s"' % (column, YES), 'column_id': column}, 'color': PALETTE['both']})
        styles.append({'if': {'filter_query': '{%s} = "%s"' % (column, NO), 'column_id': column}, 'color': PALETTE['grey']})
    return styles
