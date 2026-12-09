"""Resumo visual do KML: linhas distintas e feições com unidades separadas."""
from urllib.parse import quote
import math
from dash import html
from .central_layout import find, scene_chrome
from .scene_presentation import add_card_help
from .kml_feature_table import table_content, feature_table_help
from .help_content import explanation, FILTER_ACTION

SENSE_COUNTERS = {
    'kml-ida':'only_ida', 'kml-volta':'only_volta',
    'kml-ida-volta':'both_directions', 'kml-unknown-sense':'no_direction',
}
FEATURE_SENSE_COUNTERS = {
    'kml-feature-ida':'features_only_ida', 'kml-feature-volta':'features_only_volta',
    'kml-feature-unknown-sense':'features_no_direction',
}
COUNTERS = {
    **SENSE_COUNTERS, **FEATURE_SENSE_COUNTERS, 'metric-lines':'lines', 'kml-active':'active',
    'kml-outside':'outside', 'kml-bank':'bank', 'kml-no-bank':'outside_bank',
    'kml-both':'both', 'kml-only':'only_kml', 'kml-flow-total':'lines',
    'metric-features':'total',
}
ACTION_FILTERS = {
    'metric-lines':('match','all'), 'metric-features':None,
    'kml-ida':('sense','only_I'), 'kml-volta':('sense','only_V'),
    'kml-ida-volta':('sense','both'), 'kml-unknown-sense':('sense','none'),
    'kml-feature-ida':('feature_sense','only_I'), 'kml-feature-volta':('feature_sense','only_V'),
    'kml-feature-unknown-sense':('feature_sense','none'),
    'kml-active':('active','yes'), 'kml-outside':('active','no'),
    'kml-bank':('bank','yes'), 'kml-no-bank':('bank','no'),
    'kml-both':('match','both'),
    'kml-only':('match','only_kml'),
    **{key+'-bar':('active' if key in ('kml-active','kml-outside') else 'bank',value)
       for key,value in [('kml-active','yes'),('kml-outside','no'),('kml-bank','yes'),('kml-no-bank','no')]},
}


def card(title, content, info, key):
    heading=html.Div([html.I(className='section-beacon'),html.H2(title)],className='scene-section-title')
    add_card_help(heading,info,key+'-tooltip')
    return html.Section([heading,*content],className='panel chart-panel kml-summary-card')


def action(key, children, css='', **props):
    return html.Button(children,id=key,n_clicks=0,type='button',className=css,
                       **{'aria-pressed':'false',**props})


def count(key, label, css=''):
    return action(key,[html.Span(label),html.Strong('—',id=key+'-value')],
                  'kml-count-row '+css)


def direction(key, label, arrow, unit='linhas', css=''):
    return action(key,[
        html.Span([html.I(arrow,**{'aria-hidden':'true'}),label],className='kml-direction-name'),
        html.Strong('—',id=key+'-value'),
        html.Small([html.Span(id=key+'-percent'),' das '+unit]),
    ],'kml-direction '+key+' '+css)


def chart_legend(key, label, css='', percent=True):
    return action(key,[
        html.Span(label,className='kml-chart-label'),
        html.Div([html.Strong('—',id=key+'-value'),
                  *([html.Small(id=percent if isinstance(percent,str) else key+'-percent')] if percent else [])],className='kml-chart-values'),
    ],'kml-chart-legend '+css)


def active_chart_styles(summary):
    """Dois setores com lacunas; o recorte do botão acompanha a área do setor."""
    total=summary['lines'];counts=[summary['active'],summary['outside']]
    nonempty=sum(value>0 for value in counts);angle=-90
    styles=[]
    for value,color in zip(counts,('#2bcac0','#dda71f')):
        if not value or not total:
            styles.append({'visibility':'hidden'});continue
        span=(360-8*nonempty)*value/total
        start=angle+4;end=start+span;angle=end+4
        def point(radius,degrees):
            radians=math.radians(degrees)
            return (75+radius*math.cos(radians),75+radius*math.sin(radians))
        def fmt(point):return f'{point[0]:.3f} {point[1]:.3f}'
        outer,inner,corner=70,51,3
        co=math.degrees(corner/outer);ci=math.degrees(corner/inner)
        # Keep small categories visible without rounding past their actual size.
        co=min(co,span/4);ci=min(ci,span/4)
        large=lambda arc:int(arc>180)
        path=(f'M {fmt(point(outer,start+co))} A {outer} {outer} 0 {large(span-2*co)} 1 {fmt(point(outer,end-co))} '
              f'Q {fmt(point(outer,end))} {fmt(point(outer-corner,end))} L {fmt(point(inner+corner,end))} '
              f'Q {fmt(point(inner,end))} {fmt(point(inner,end-ci))} A {inner} {inner} 0 {large(span-2*ci)} 0 {fmt(point(inner,start+ci))} '
              f'Q {fmt(point(inner,start))} {fmt(point(inner+corner,start))} L {fmt(point(outer-corner,start))} '
              f'Q {fmt(point(outer,start))} {fmt(point(outer,start+co))} Z')
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 150 150"><path d="{path}" fill="{color}"/></svg>'
        steps=max(2,math.ceil(span/3))
        angles=[start+span*i/steps for i in range(steps+1)]
        polygon=[point(outer,a) for a in angles]+[point(inner,a) for a in reversed(angles)]
        clip='polygon('+','.join(f'{x/1.5:.3f}% {y/1.5:.3f}%' for x,y in polygon)+')'
        styles.append({'backgroundImage':'url("data:image/svg+xml,'+quote(svg,safe='')+'")','clipPath':clip})
    return styles


def bank_bar(key, label, css):
    return html.Div([
        chart_legend(key,label,css),
        action(key+'-bar',html.Span(id=key+'-fill',className='kml-bank-fill',**{'aria-hidden':'true'}),
               'kml-bank-track '+css,**{'aria-label':'Filtrar linhas '+label.lower()}),
    ],className='kml-bank-row')


def model_flow_style(summary, combined=False):
    """Espessuras proporcionais; zero não cria uma ramificação artificial."""
    total=summary['lines']
    # Mesmas bordas do CSS: origem com 25% e destinos com 49% da largura.
    start_x,end_x=280*.25,280*(1-.49)
    bend_x=(start_x+end_x)/2
    paths=[]
    top=75
    branches=((summary['only_kml'],43,'#2bcac0'),(summary['both'],163,'#40c548'))
    if combined: branches=((summary['only_kml'],30,'#2bcac0'),(summary['both'],105,'#40c548'),(summary['only_model'],180,'#dda71f'))
    for value,center,color in branches:
        thickness=58*value/total if total else 0
        bottom=top+thickness
        if thickness:
            y1,y2=center-thickness/2,center+thickness/2
            path=(f'M {start_x} {top:.3f} C {bend_x} {top:.3f}, {bend_x} {y1:.3f}, {end_x} {y1:.3f} '
                  f'L {end_x} {y2:.3f} C {bend_x} {y2:.3f}, {bend_x} {bottom:.3f}, {start_x} {bottom:.3f} Z')
            paths.append(f'<path d="{path}" fill="{color}" fill-opacity=".32" stroke="{color}" stroke-opacity=".55" stroke-width=".6"/>')
        top=bottom
    # Recorta também a meia espessura do contorno, sem sobrepor o vidro dos quadros.
    svg=(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 210">'
         f'<defs><clipPath id="links-gap"><rect x="{start_x}" y="0" width="{end_x-start_x}" height="210"/></clipPath></defs>'
         '<g clip-path="url(#links-gap)">'+''.join(paths)+'</g></svg>')
    return {'backgroundImage':'url("data:image/svg+xml,'+quote(svg,safe='')+'")'}


def model_node(key,label,percent_id,css):
    return action(key,[html.Span(label),html.Div([
        html.Strong('—',id=key+'-value'),html.Small(id=percent_id)
    ],className='kml-flow-numbers')],'kml-flow-node '+css)


def kml_layout(layout, source_label='KML', peer_label='modelo', page='kml'):
    total=card(f'Linhas encontradas no {source_label}',[
        action('metric-lines',[html.Strong('—',id='metric-lines-value'),html.Span('linhas distintas')],'kml-total'),
        html.Div(className='source-total-divider',**{'aria-hidden':'true'}),
        html.Div([
            direction('kml-ida','Só ida','→'),direction('kml-volta','Só volta','←'),
            direction('kml-ida-volta','Ida e volta','⇄'),direction('kml-unknown-sense','Sem sentido identificado','?'),
        ],className='kml-direction-grid'),
    ],explanation(
      f'Conta as linhas distintas encontradas no {source_label}, conforme os filtros. Cada Linha ID conta uma vez, mesmo com vários desenhos.',
      [('Linha ID (linha_id)', 'Código de uma linha. Uma feição é um desenho associado a esse código; a mesma linha pode ter várias feições.'),
       ('Só ida / Só volta / Ida e volta', 'Agrupa as linhas pelos sentidos identificados em seus desenhos. Os sentidos seguem a informação recebida em linha_sentido; não são deduzidos pela posição no mapa.'),
       ('Sem sentido identificado', 'Nenhum desenho da linha tem ida ou volta identificada. Não significa ausência de traçado. No KML, pode ser informação que não foi fornecida.')],
      example='Uma linha com dois desenhos de ida conta como uma linha em “Só ida”. Se houver também um desenho sem sentido, ela continua nesse grupo. Os quatro grupos somam o total de linhas.',
      action=FILTER_ACTION),'kml-lines-card')
    active=card('Lista de ativas',[
        html.Div([
            html.Div([
                action('kml-active-bar','', 'kml-chart-sector kml-chart-sector--active',**{'aria-label':'Filtrar linhas na lista de ativas'}),
                action('kml-outside-bar','', 'kml-chart-sector kml-chart-sector--outside',**{'aria-label':'Filtrar linhas fora da lista de ativas'}),
                html.Div([html.Strong('—',id='kml-active-percent'),html.Span('na lista de ativas')],className='kml-active-center'),
            ],className='kml-active-ring'),
            html.Div([
                chart_legend('kml-active','Na lista','is-present',percent='kml-active-side-percent'),
                chart_legend('kml-outside','Fora da lista','is-absent'),
            ],className='kml-active-legend'),
        ],className='kml-active-chart'),
    ],explanation(
      f'Compara as linhas distintas do {source_label} com a tabela de linhas ativas recebida.',
      [('Na lista', 'A Linha ID aparece na tabela de ativas.'),
       ('Fora da lista', 'A Linha ID não aparece nessa tabela. Isso, sozinho, não comprova que esteja inativa.'),
       ('Porcentagem', 'Parcela das linhas deste filtro em cada grupo. A contagem é de linhas, não de feições.')],
      example='Se encontramos 10 linhas e 8 estão na lista de ativas, o círculo mostra 80% na lista e 20% fora dela.',
      action='Clique em um setor do círculo ou em um valor para filtrar. Clique novamente no mesmo item para remover o filtro.'),'kml-active-card')
    bank=card('Cadastro no banco',[
        html.Div([
            bank_bar('kml-bank','Presentes no banco','is-present'),
            bank_bar('kml-no-bank','Ausentes no banco','is-absent'),
            html.Div([html.Span('0%'),html.Span('50%'),html.Span('100%')],className='kml-bank-scale',**{'aria-hidden':'true'}),
        ],className='kml-bank-chart'),
        html.P(id='kml-bank-reference',className='kml-reference-note'),
    ],explanation(
      f'Verifica se as linhas distintas do {source_label} aparecem na tabela geral do banco recebida.',
      [('Presentes / Ausentes no banco', 'A Linha ID existe ou não existe na tabela de referência. Isso independe de estar na lista de ativas ou de ter sentidos cadastrados.'),
       ('Escala das barras', 'As duas usam de 0% a 100% das linhas deste filtro. Uma barra maior representa uma proporção maior.'),
       ('Sem referência', 'Quando a tabela do banco não está disponível, não é possível afirmar presença ou ausência.')],
      example='Uma linha pode estar presente no banco e, ao mesmo tempo, não ter volta cadastrada. Aqui ela conta como presente.',
      action='Clique em uma barra ou em um valor para filtrar. Clique novamente para remover o filtro.'),'kml-bank-card')
    model=card(f'Presença no {peer_label}',[
        html.Div([
            html.Div([html.Span(source_label.upper()),html.Strong('—',id='kml-flow-total-value'),html.Small('linhas')],className='kml-flow-source'),
            model_node('kml-only',f'Somente no {source_label}','kml-only-percent','kml-flow-only'),
            model_node('kml-both',f'Também no {peer_label}','kml-model-percent','kml-flow-both'),
        ],id='kml-model-flow',className='kml-model-flow'),
    ],explanation(
      f'Divide as linhas do {source_label} entre as exclusivas dessa fonte e as que também aparecem no {peer_label}.',
      [(f'Somente no {source_label}', f'Linha com desenho no {source_label}, sem desenho no {peer_label}.'),
       (f'Também no {peer_label}', 'A mesma Linha ID aparece nas duas fontes. Os desenhos não precisam ter a mesma geometria nem o mesmo sentido.'),
       ('Ligações', 'A espessura representa a proporção de linhas de cada grupo. A comparação de presença usa as fontes recebidas completas.')],
      example='Se há 10 linhas nesta fonte e 4 também aparecem na outra, os grupos mostram 6 exclusivas e 4 compartilhadas.',
      action=FILTER_ACTION),'kml-model-card')
    if page=='routes':
        total.children[0].children[1].children='Linhas encontradas'
        model=card('Linhas por fonte',[html.Div([
            html.Div([html.Span('TOTAL'),html.Strong('—',id='kml-flow-total-value'),html.Small('linhas')],className='kml-flow-source'),
            model_node('kml-only','Só KML','kml-only-percent','kml-flow-only'),
            model_node('kml-both','KML e modelo','kml-model-percent','kml-flow-both'),
            model_node('kml-only-model','Só modelo','kml-only-model-percent','kml-flow-model'),
        ],id='kml-model-flow',className='kml-model-flow totals-source-flow')],
        explanation(
        'Mostra de quais fontes vêm as linhas encontradas. Cada Linha ID pertence a um dos três grupos.',
        [('Só KML / Só modelo', 'Linhas que aparecem exclusivamente naquela fonte.'),
         ('KML e modelo', 'A mesma Linha ID tem desenho nas duas fontes. Ela conta uma vez neste grupo e no total.'),
         ('Referência da comparação', 'A presença nas fontes considera as bases completas recebidas, antes dos filtros.')],
        example='3 linhas só no KML, 2 nas duas fontes e 4 só no modelo representam 9 linhas distintas, mesmo que tenham mais de 9 feições.',
        action=FILTER_ACTION),'totals-sources-card')
    features=card('Feições totais' if page=='routes' else f'Feições do {source_label}',[
        action('metric-features',[html.Strong('—',id='metric-features-value'),html.Span('feições no total')],'kml-total'),
        html.Div(className='source-total-divider',**{'aria-hidden':'true'}),
        html.Div([
            direction('kml-feature-ida','Só ida','→','feições','kml-ida'),
            direction('kml-feature-volta','Só volta','←','feições','kml-volta'),
            direction('kml-feature-unknown-sense','Sem sentido identificado','?','feições','kml-unknown-sense'),
        ],className='kml-direction-grid kml-feature-direction-grid'),
    ],explanation(
      f'Conta cada feição (desenho) do {source_label} dentro dos filtros. Vários desenhos da mesma Linha ID são preservados.',
      [('Só ida / Só volta', 'Feições com aquele sentido identificado na informação recebida.'),
       ('Sem sentido identificado', 'O desenho existe, mas não há informação que o identifique como ida ou volta. O sentido não é deduzido do traçado.'),
       ('Total de feições', 'Conta cada desenho uma vez. Linhas são códigos distintos; feições são os desenhos associados a eles.')],
      example='Uma linha com um desenho de ida, um de volta e outro sem sentido representa 1 linha e 3 feições.',
      action='Clique em um valor para filtrar as feições daquele grupo. Clique novamente para remover o filtro.'),'kml-features-card')
    find(layout,css='scene-left').children=[total,model,active,bank]
    find(layout,id='line-overview').children=[features,
        card('Feições por linha',table_content(source_label),feature_table_help(source_label),'kml-feature-table-card')]
    find(layout,id='close-detail').children='Voltar à análise'
    find(layout,id='line-inspection').children[0].children[0].id='kml-detail-title'
    scroll=find(layout,css='table-scroll')
    scroll.children=[child for child in scroll.children if 'line-table-note' not in getattr(child,'className','').split()]
    layout.className+=' analysis-layout kml-lines-layout'
    return scene_chrome(layout,page)
