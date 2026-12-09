# Portfólio de geoprocessamento e desenvolvimento

Trabalho com dados geográficos, rastros de GPS e redes de transporte. Os projetos abaixo mostram como comparo trajetos, valido bases espaciais e apresento os resultados em mapas e painéis. Cada projeto inclui instruções de execução.

## Por onde começar

Para testar a seleção de viagens com dados fictícios, execute o comando abaixo a partir da pasta do repositório. O exemplo usa apenas a biblioteca padrão do Python e exibe a pontuação de cada viagem.

```sh
python3 projetos/selecao-de-viagens/exemplo.py
```

## Mobilidade e redes de transporte

| Projeto | O que faz |
| --- | --- |
| [Seleção de viagens representativas](projetos/selecao-de-viagens) | Classifica viagens de GPS com um *score* ponderado que considera direção, extensão do percurso, amplitude espacial e regularidade do rastreamento. |
| [Auditoria de rotas](projetos/painel-de-rotas) | Compara trajetos de diferentes fontes e permite investigar divergências por linha e sentido em um mapa interativo. |
| [Associação de rastros GPS à rede](projetos/gps-na-malha) | Associa pontos de uma viagem aos trechos da rede viária com ArcPy. |
| [Malha viária direcionada](projetos/malha-direcionada) | Transforma trechos em nós e arestas e representa os sentidos de circulação. |
| [Destinos pela rede](projetos/destinos-pela-rede) | Calcula rotas entre origens e destinos para identificar o destino mais próximo pela rede. |

## Processamento e qualidade de dados espaciais

| Projeto | O que faz |
| --- | --- |
| [ETL espacial](projetos/etl-espacial) | Demonstra a validação e a reprojeção de polígonos. Inclui dois scripts Python de um fluxo FME e um exemplo executável com dados fictícios. |
| [Inventário geográfico](projetos/inventario-geografico) | Lista camadas e campos de geodatabases e mede a presença de valores ausentes. |
| [Conciliação cadastral](projetos/conciliacao-cadastral) | Compara uma camada geográfica com uma planilha e identifica registros presentes em apenas uma das fontes. |
| [Leitor de KML e KMZ](projetos/leitor-kml) | Extrai atributos de pontos e polígonos, inclusive de tabelas HTML na descrição das feições. |
| [Publicação no GeoServer](projetos/publicacao-geoserver) | Importa dados para PostGIS e publica camadas e estilos pela API do GeoServer. |
| [Sincronização com FeatureLayer](projetos/sincronizacao-featurelayer) | Atualiza registros por chave e verifica o resultado de cada atualização. |

## Cartografia e análise territorial

- [Painel territorial](projetos/painel-territorial) — seleção de áreas no mapa, filtros, indicadores e exportação das geometrias selecionadas.
- [Cartografia interativa](projetos/cartografia-interativa) — cruzamento de pontos e polígonos, agrupamento de marcadores e mapas de calor.

## Outros projetos

- [Controle de gastos](projetos/financas) — validação de valores e datas e cálculo de ciclos de fatura.
- [Modelagem procedural](projetos/modelagem-procedural) — geração de uma cena no Blender a partir de geometria definida em Python.
