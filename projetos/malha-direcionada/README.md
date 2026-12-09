# Malha viária direcionada

Gera nós e arestas por coincidência exata dos extremos. A extensão é calculada em metros e expressa em quilômetros. Um atributo de sentido pode expandir trechos bidirecionais.

## Execução

Execute python malha.py trechos.gpkg rede.gpkg --campo-sentido direcao. Para dados em graus, informe --crs-metrico com uma projeção adequada.

O notebook preparacao.ipynb mantém as 26 células da preparação e cria uma rede fictícia no diretório exemplo_malha. Execute em uma pasta de trabalho separada.
