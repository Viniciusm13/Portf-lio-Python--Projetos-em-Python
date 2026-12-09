# Processamento de polígonos

O arquivo fluxo.json preserva os tipos e as conexões entre os 68 transformadores do fluxo FME e seus destinos, com identificadores novos. O programa Python demonstra a validação, reprojeção, cálculo de área e gravação local com dados artificiais.

## Execução

Execute python processar.py. Com dados próprios, use --entrada, --crs-metrico e --saida. O grafo é documentação técnica. A versão pública não inclui o workspace executável nem a configuração Oracle.

Os dois arquivos em transformadores/ são os scripts PythonCaller extraídos, com configuração explícita. Para executar auditar_camada.py no FME com ArcPy, defina GIS_CAMADA_QA para uma cópia de teste. O reparo pode alterar geometrias. O segundo PythonCaller recebe as feições do fluxo e usa GIS_EPSG para identificar o CRS da entrada.
