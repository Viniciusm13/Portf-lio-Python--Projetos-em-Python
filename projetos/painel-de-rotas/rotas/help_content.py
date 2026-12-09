"""Readable, shared card explanations. Examples describe counts, never source data."""
from dash import html
from hashlib import sha256


def explanation(summary, definitions=(), *, example=None, action=None):
    """One idea per paragraph, followed by definitions and a labelled example."""
    children = [html.P(summary, className='card-help-summary')]
    if definitions:
        children.append(html.Dl([
            html.Div([html.Dt(term), html.Dd(meaning)], className='card-help-definition')
            for term, meaning in definitions
        ], className='card-help-definitions'))
    if example:
        children.append(html.Div([
            html.Strong('Exemplo ilustrativo'), html.P(example)
        ], className='card-help-example'))
    if action:
        children.append(html.P(action, className='card-help-action'))
    return html.Div(children, className='card-help')


FILTER_ACTION = 'Clique em um valor ou grupo para filtrar. Clique novamente no mesmo item para remover esse filtro.'


def _filter_help(scope, key, label, description, example):
    """A zero-layout help trigger; its visual tooltip is rendered over the map."""
    identifier = 'nav-'+scope+'-help-'+sha256(str(key).encode('utf-8')).hexdigest()[:12]
    return html.Div([
        html.Button('?', type='button', className='filter-help-info',
                    **{'aria-label':'Sobre o filtro '+str(label), 'aria-describedby':identifier}),
        html.Div([
            html.P(description),
            html.Div([html.Strong('Exemplo ilustrativo'), html.P(example)], className='column-field-example'),
        ], id=identifier, className='column-field-description', role='tooltip'),
    ], className='column-field-help'+(' analysis-filter-help' if scope=='analysis' else ''))


def analysis_filter_help(control_id, label, options=None):
    """Inline help for every general sidebar filter, using its actual options."""
    key = str(control_id).removeprefix('line-')
    name = str(label)
    available = []
    for item in options or []:
        if isinstance(item, dict):
            value, text = item.get('value'), item.get('label', item.get('value', ''))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            value, text = item
        else:
            value = text = item
        available.append((str(value), str(text)))

    def choice(value, default):
        return next((text for code, text in available if code == str(value)),
                    next((text for code, text in available if code != 'all'), default))

    if key == 'search':
        description = ('Busca por um trecho de código ou nome nos campos de consulta da aba. '
                       'A pesquisa é aplicada enquanto você digita e combina com os demais filtros. '
                       'Para um atributo específico da tabela, use o filtro da própria coluna abaixo.')
        example = 'Digite FIC-001 para procurar esse código de linha. Apague o texto para remover apenas a busca.'
    elif key == 'active':
        description = ('Compara a Linha ID com a lista de linhas ativas recebida. Estar fora dessa lista não comprova, '
                       'por si só, que a linha esteja inativa. Essa verificação é independente do cadastro no banco.')
        example = f'Selecione “{choice("yes", "Na lista de ativas")}” para manter apenas as linhas presentes na lista recebida.'
    elif key == 'source' and 'feição' in name.casefold():
        description = ('Seleciona a fonte de cada desenho: KML ou modelo. Aqui o filtro é por feição; '
                       'uma mesma Linha ID pode ter desenhos nas duas fontes.')
        example = f'Selecione “{choice("KML", "KML")}” para manter os desenhos dessa fonte, mesmo quando a linha também existir na outra.'
    elif key == 'source':
        description = ('Seleciona onde a Linha ID foi encontrada. As opções “incluindo ambas” também aceitam linhas '
                       'presentes nas duas fontes; as opções “apenas” mantêm somente as exclusivas. '
                       'Linhas sem KML nem modelo podem continuar no cadastro por constarem no banco ou na lista de ativas.')
        example = f'Selecione “{choice("both", "No KML e no modelo")}” para ver linhas com desenhos nas duas fontes, contando cada Linha ID uma vez.'
    elif key == 'bank':
        description = ('Verifica se a Linha ID consta na tabela geral do banco recebida. Estar no banco não significa '
                       'ter os dois sentidos cadastrados. “Sem referência”, quando disponível, indica que essa comparação não pôde ser feita.')
        example = f'Selecione “{choice("yes", "Presentes no banco")}” para manter linhas que constam nessa referência, independentemente da lista de ativas.'
    elif key == 'senses':
        description = ('Compara os sentidos cadastrados no banco com os encontrados nas fontes. As opções distinguem '
                       'cobertura completa, parcial, ausente e falta de cadastro. Também permitem detalhar ida ou volta por fonte. '
                       'Ter um sentido no banco e ter seu desenho identificado são verificações diferentes.')
        example = f'Selecione “{choice("bank_no_volta", "Banco · Sem volta cadastrada")}” para ver linhas do banco sem volta cadastrada; isso não afirma se existe um desenho sem sentido informado.'
    elif key == 'found':
        description = ('Indica se a Linha ID tem registro encontrado no KML ou no modelo. Linhas conhecidas apenas pelo '
                       'banco ou pela lista de ativas podem aparecer na tabela geral sem desenho encontrado nas fontes. '
                       'Este filtro não classifica falhas de processamento.')
        example = f'Selecione “{choice("no", "Sem registro")}” para consultar linhas ainda ausentes das duas fontes; elas não terão traçado para mostrar no mapa.'
    elif key == 'indicated':
        origin = name.removeprefix('Sentido no ').removeprefix('Sentido na ')
        description = (f'Verifica se a informação de sentido foi preenchida na origem ({origin}). '
                       'Ter algum texto no campo original não é o mesmo que ter ida ou volta identificada em linha_sentido. '
                       'No KML, um campo sem informação pode ser um dado que não foi recebido; o dashboard não adivinha o sentido.')
        example = f'Selecione “{choice("no", "Não informado")}” para consultar desenhos sem essa informação na origem, preservando seus traçados.'
    elif key == 'identified':
        description = ('Seleciona desenhos com ou sem sentido identificado nos dados da análise. A identificação usa '
                       'a informação de linha e sentido disponível, sem deduzir ida ou volta pela aparência do mapa. '
                       'Uma linha ter ida cadastrada no banco não torna automaticamente todo desenho dela uma ida.')
        example = f'Selecione “{choice("no", "Sem dado de sentido")}” para ver desenhos cujo sentido permanece sem identificação.'
    elif key == 'sense':
        description = ('Agrupa linhas distintas pelos sentidos identificados em seus desenhos: só ida, só volta, '
                       'ida e volta ou nenhum sentido. Cada Linha ID pertence a um grupo, mesmo que tenha várias feições. '
                       'Uma linha com ida identificada e outro desenho sem sentido continua em “Só ida”.')
        example = f'Selecione “{choice("both", "Ida e volta")}” para ver linhas que têm pelo menos um desenho identificado de ida e outro de volta.'
    elif key == 'feature_sense':
        description = ('Seleciona o sentido de cada feição, ou seja, de cada desenho. Diferente do filtro de linhas, '
                       'mantém apenas os desenhos do grupo escolhido. Um desenho sem sentido continua sendo um traçado existente, '
                       'com informação de sentido ainda ausente.')
        example = f'Selecione “{choice("only_I", "Só ida")}” para manter apenas as feições identificadas como ida; os desenhos de volta da mesma linha ficam fora desse recorte.'
    elif key == 'match':
        if 'fonte' in name.casefold():
            description = ('Divide as linhas encontradas em só KML, KML e modelo ou só modelo. Cada Linha ID conta '
                           'uma vez no grupo; vários desenhos da mesma linha são preservados. A presença considera as fontes recebidas completas.')
            example = f'Selecione “{choice("both", "KML e modelo")}” para consultar linhas presentes nas duas fontes, com seus desenhos disponíveis no recorte.'
        else:
            peer = name.removeprefix('Presença no ')
            description = (f'Verifica se as linhas desta aba também têm desenho no {peer}. A comparação é pela Linha ID: '
                           'os desenhos não precisam ter a mesma geometria nem o mesmo sentido. As bases completas recebidas são a referência dessa presença.')
            example = f'Selecione “{choice("both", "Também no "+peer)}” para manter linhas presentes nas duas fontes; isso não duplica a quantidade de linhas distintas.'
    elif key == 'operation':
        description = ('Seleciona a classificação da operação informada para os desenhos, como Rodoviário ou Urbano. '
                       'A classificação vem dos dados recebidos e não é decidida pelo formato da rota. '
                       'Na aba Modelo, a análise continua considerando somente desenhos existentes.')
        example = f'Selecione “{choice("Rodoviário", "Rodoviário")}” para manter os registros com essa operação informada.'
    else:
        description = f'Restringe os resultados pelo critério “{name}”. As opções disponíveis são as apresentadas nesta aba e combinam com os outros filtros.'
        example = 'Selecione uma opção disponível e observe o mesmo recorte nos indicadores, no mapa e na tabela. Volte à opção de todas as linhas para remover esse critério.'
    return _filter_help('analysis', control_id, label, description, example)


def column_help(key, label):
    """Explain known columns without inventing meanings for imported attributes.

    Names stay exactly as received in the table. The same `situacao` key has a
    different meaning in the consolidated registry and in raw source tables.
    """
    field = str(key).casefold()
    name = ' / '.join(map(str, label)) if isinstance(label, (list, tuple)) else str(label)
    descriptions = {
        'linha_id': ('Código que identifica a linha. Preserve zeros, hífens e outros caracteres; uma mesma Linha ID pode ter vários desenhos.',
                     'Escolha “Igual a” e digite FIC-001 para procurar somente esse código.'),
        'linha_sentido': ('Identificação da linha acompanhada do sentido recebido. I indica ida e V indica volta. Um campo vazio não autoriza deduzir o sentido pela geometria.',
                          'Escolha “Contém” e digite _I para procurar valores recebidos com esse trecho. Use “Está vazio” para os registros sem esse dado.'),
        'objectid': ('Identificador do registro dentro da camada original. É diferente da Linha ID e pode se repetir em camadas de fontes diferentes.',
                     'Escolha “Igual a” e digite 25 para procurar registros com esse identificador.'),
        'name': ('Nome da feição recebido na camada original. Pode ser diferente do nome cadastral da linha.',
                 'Escolha “Contém” e digite um trecho do nome exibido na coluna Name.'),
        'nome': ('Nome da linha mostrado no cadastro consolidado. Quando não há nome informado, pode ser formado a partir da origem e do destino disponíveis.',
                 'Escolha “Contém” e digite localidade para procurar esse trecho, inclusive em Localidade 01.'),
        'nome_linha': ('Nome da linha informado na base recebida.',
                       'Escolha “Contém” e digite um trecho do nome da linha.'),
        'feicao': ('Identificação de cada desenho exibido nesta tabela. Várias feições podem pertencer à mesma Linha ID.',
                   'Escolha “Igual a” e copie o identificador de uma feição exibida na tabela.'),
        'fonte': ('Base de onde veio o desenho: KML ou MODELO. A mesma linha pode aparecer nas duas fontes.',
                  'Escolha “Igual a” e digite KML para manter apenas as feições dessa fonte.'),
        'origem': ('Origem informada para a linha nos dados recebidos. Não é calculada pelo primeiro ponto do desenho.',
                   'Escolha “Contém” e digite localidade 01 para encontrar Localidade 01, sem depender de acentos ou maiúsculas.'),
        'destino': ('Destino informado para a linha nos dados recebidos. Não é calculado pelo último ponto do desenho.',
                    'Escolha “Contém” e digite localidade 03 para procurar esse destino.'),
        'cd_ibge_origem': ('Código IBGE do município de origem informado no cadastro. É um identificador, não uma quantidade.',
                           'Escolha “Igual a” e cole o código completo exibido na tabela.'),
        'cd_ibge_destino': ('Código IBGE do município de destino informado no cadastro. É um identificador, não uma quantidade.',
                            'Escolha “Igual a” e cole o código completo exibido na tabela.'),
        'ibge_municipio_origem': ('Código IBGE do município de origem recebido na camada. O valor original é preservado.',
                                  'Escolha “Igual a” e cole o código completo exibido nessa coluna.'),
        'ibge_municipio_destino': ('Código IBGE do município de destino recebido na camada. O valor original é preservado.',
                                   'Escolha “Igual a” e cole o código completo exibido nessa coluna.'),
        'operadora': ('Nome da operadora informado nos cadastros recebidos. Quando disponível, a razão social é usada na consolidação.',
                      'Escolha “Contém” e digite um trecho do nome da empresa.'),
        'razao_social': ('Razão social da empresa, conforme recebida na base original.',
                         'Escolha “Contém” e digite um trecho da razão social exibida na tabela.'),
        'nome_fantasia': ('Nome fantasia da empresa, conforme recebido na base original. Pode ser diferente da razão social.',
                          'Escolha “Contém” e digite um trecho do nome fantasia.'),
        'cnpj': ('CNPJ recebido no cadastro. Trate-o como identificação e preserve a formatação exibida, inclusive zeros.',
                 'Escolha “Contém” e digite 0001 para procurar esse trecho nos valores recebidos.'),
        'operacao': ('Classificação da operação informada na base, como Rodoviário ou Urbano. O dashboard não decide essa classificação pelo traçado.',
                     'Escolha “Igual a” e digite Rodoviário para filtrar essa operação.'),
        'itinerario': ('Descrição do itinerário recebida no cadastro, incluindo os locais ou vias informados. Não é uma lista gerada a partir do mapa.',
                       'Escolha “Contém” e digite um município ou uma via citada no itinerário.'),
        'ativa': ('Presença da Linha ID na lista de ativas recebida. “Fora da lista” não comprova, por si só, que a linha esteja inativa.',
                  'Escolha “Igual a” e digite Presente para manter as linhas que estão na lista de ativas.'),
        'banco': ('Presença da Linha ID na tabela geral do banco recebida. Essa presença independe de ter ida ou volta cadastrada.',
                  'Escolha “Igual a” e digite Ausente para ver linhas que não constam nessa referência.'),
        'kml': ('Indica se a Linha ID foi encontrada no KML. Cada linha conta uma vez, mesmo que tenha vários desenhos dessa fonte.',
                'Escolha “Contém” e digite Sim para manter as linhas encontradas no KML.'),
        'modelo': ('Indica se a Linha ID foi encontrada no modelo. Cada linha conta uma vez, mesmo que tenha vários desenhos dessa fonte.',
                   'Escolha “Contém” e digite Sim para manter as linhas encontradas no modelo.'),
        'feicoes_kml': ('Quantidade de desenhos do KML associados à Linha ID. Não é a quantidade de linhas distintas.',
                        'Escolha “Maior que” e digite 1 para encontrar linhas com mais de uma feição KML.'),
        'feicoes_modelo': ('Quantidade de desenhos do modelo associados à Linha ID. Não é a quantidade de linhas distintas.',
                           'Escolha “Maior que” e digite 1 para encontrar linhas com mais de uma feição do modelo.'),
        'feicoes': ('Quantidade total de desenhos associados à Linha ID, somando as fontes. Uma linha pode ter várias feições.',
                    'Escolha “Igual a” e digite 0 para procurar linhas sem feições encontradas neste cadastro consolidado.'),
        'sem_sentido_kml': ('Quantidade de feições KML da linha sem sentido identificado nos dados recebidos. Isso não significa ausência de desenho.',
                            'Escolha “Maior que” e digite 0 para procurar linhas com pelo menos uma feição KML sem esse dado.'),
        'sem_sentido_modelo': ('Quantidade de feições do modelo da linha sem sentido identificado nos dados recebidos.',
                               'Escolha “Maior que” e digite 0 para procurar linhas com pelo menos uma feição do modelo sem esse dado.'),
        'sentidos': ('Compara os sentidos encontrados nas fontes com os cadastrados no banco. “Fora do banco” informa sentidos encontrados que não constam nessa referência.',
                     'Se o valor for “1 de 2”, um dos dois sentidos cadastrados foi encontrado. Use “Contém” com 1 de 2 para localizar esse texto.'),
        'situacao_cadastral': ('Situação da linha informada no cadastro recebido. Quando a informação vem da lista de ativas, essa origem é preservada na consolidação.',
                               'Escolha “Igual a” e digite Ativa para procurar esse valor informado.'),
        'cadastro_fonte': ('Indica quais bases forneceram as informações cadastrais consolidadas, como nome, origem ou operadora. Não indica apenas a fonte do desenho.',
                           'Escolha “Contém” e digite Banco para procurar cadastros que usaram essa referência.'),
        'sentido': ('Valor de sentido recebido no atributo original. A informação é preservada; um valor vazio significa que esse campo não foi fornecido ou preenchido.',
                    'Use “Está vazio” para procurar registros sem valor nesse campo. Para um código específico, copie o valor exibido na tabela e use “Igual a”.'),
        'indicado': ('Informação de sentido registrada na origem, conforme exibida nesta tabela. Não é um sentido adivinhado pela posição do desenho.',
                     'Use “Está vazio” para procurar campos vazios ou “Igual a” com um valor exibido na coluna.'),
        'identificado': ('Informa se o desenho tem sentido identificado nos dados usados pela análise. Não é a presença de qualquer sentido da linha no banco.',
                         'Escolha “Contém” e digite Sim para manter os registros identificados.'),
        'arquivo': ('Arquivo de origem informado para o desenho. Esse nome não substitui a Linha ID.',
                    'Escolha “Contém” e digite .kml para procurar nomes que incluam essa extensão.'),
        'km': ('Quilometragem informada para o registro, conforme os dados recebidos. Não é recalculada ao mudar o zoom ou a elevação do mapa.',
               'Se a coluna for numérica, escolha “Maior que” e digite 100 para procurar valores superiores a 100.'),
        'km_tab': ('Quilometragem de referência informada no atributo KM_TAB da base recebida. O dashboard preserva esse valor.',
                   'Escolha “Maior que” e digite 100 para procurar valores numéricos acima de 100 nessa coluna.'),
        'km_geom': ('Quilometragem geométrica informada no atributo KM_GEOM da base recebida. A apresentação 3D e o zoom não alteram esse valor.',
                    'Escolha “Maior que” e digite 100 para procurar valores numéricos acima de 100 nessa coluna.'),
        'shape_length': ('Comprimento armazenado no campo geométrico original. Sua unidade e o método de cálculo dependem da camada recebida; não o trate automaticamente como quilômetros.',
                         'Use “Está preenchido” para listar registros com esse atributo informado.'),
        'diferenca_percentual_km': ('Comparação percentual de quilometragem recebida na base. A fórmula e seus critérios não são redefinidos pelo dashboard.',
                                   'Escolha “Maior que” e digite 10 para procurar valores numéricos superiores a 10 nesse atributo.'),
        'comparacao_km': ('Resultado da comparação de quilometragens recebido no atributo original. Os nomes e critérios dessa classificação são preservados.',
                          'Copie uma classificação exibida na tabela e use “Igual a” para procurar o mesmo valor.'),
        'observacao': ('Observação textual recebida na base original. O conteúdo não é gerado a partir da aparência do mapa.',
                       'Escolha “Contém” e digite um trecho da observação; use “Está vazio” para procurar registros sem texto.'),
        'vencimento_registro': ('Vencimento do registro conforme recebido na base original. A formatação é preservada e não é uma data calculada pelo dashboard.',
                                'Se o valor exibido inclui o ano 2026, use “Contém” com 2026 para procurar esse trecho.'),
    }
    if field in ('situacao',):
        if 'identifica' in name.casefold():
            definition, example = (
                'Resume se todos, apenas parte ou nenhum dos sentidos cadastrados no banco foram encontrados. “Sem sentidos cadastrados no banco” informa ausência dessa referência.',
                'Escolha “Igual a” e digite Nenhum sentido identificado para procurar esse resultado da comparação.')
        else:
            definition, example = (
                'Situação recebida no atributo original da linha. Esse texto cadastral não é a classificação da cobertura dos sentidos.',
                'Copie um valor exibido na coluna situacao e use “Igual a” para procurar o mesmo texto.')
    elif field.startswith(('ida_', 'volta_')) and field.rsplit('_',1)[-1] in ('banco','kml','modelo'):
        direction, source = field.split('_',1)
        definition = (f'Indica se a {direction} da Linha ID está cadastrada na tabela do banco.' if source=='banco' else
                      f'Indica se a {direction} da Linha ID foi identificada nos desenhos do '+('KML.' if source=='kml' else 'modelo.'))
        definition += ' Ter esse sentido cadastrado e encontrá-lo em uma fonte são verificações diferentes.'
        example = 'Escolha “Contém” e digite Sim para procurar as linhas que atendem a essa verificação.'
    else:
        definition, example = descriptions.get(field, (
            'Atributo recebido da base original, preservado no dashboard. A definição e a codificação desse campo dependem da documentação da origem; nenhuma regra adicional é inferida aqui.',
            f'Em {name}, escolha “Contém” e copie um trecho de um valor exibido na tabela. Use “Está vazio” para procurar registros sem preenchimento.'))
    # Sidebar fields use searchable lists of actual table values. Operators
    # such as contains/equality belong only to the table's own filter row.
    search_examples = {
        'linha_id':'FIC-001', 'linha_sentido':'_I', 'objectid':'25',
        'nome':'localidade', 'nome_linha':'localidade', 'fonte':'KML',
        'origem':'localidade 01', 'destino':'localidade 03',
        'operacao':'Rodoviário', 'ativa':'Presente', 'banco':'Ausente',
        'kml':'Sim', 'modelo':'Sim', 'cnpj':'0001',
        'feicoes_kml':'2', 'feicoes_modelo':'2', 'feicoes':'0',
        'sem_sentido_kml':'1', 'sem_sentido_modelo':'1',
        'sentidos':'1 de 2', 'situacao_cadastral':'Ativa',
        'cadastro_fonte':'Banco', 'identificado':'Sim',
        'arquivo':'.kml', 'km':'100', 'km_tab':'100', 'km_geom':'100',
        'diferenca_percentual_km':'10', 'vencimento_registro':'2026',
    }
    if field.startswith(('ida_', 'volta_')) and field.rsplit('_',1)[-1] in ('banco','kml','modelo'):
        term = 'Sim'
    elif field=='situacao':
        term = 'Nenhum sentido' if 'identifica' in name.casefold() else None
    else:
        term = search_examples.get(field)
    if term:
        example = (f'Abra a lista e digite {term} na busca para localizar opções que incluam esse trecho. '
                   'Selecione o valor desejado entre os disponíveis; você pode marcar mais de um. '
                   'A busca ignora acentos e maiúsculas.')
    else:
        example = (f'Abra a lista de {name}, digite parte de um valor exibido na tabela e selecione a opção desejada. '
                   'Você pode selecionar mais de um valor. Para campos vazios, selecione “Não preenchido” quando essa opção estiver disponível.')
    return _filter_help('column', key, name, definition, example)
