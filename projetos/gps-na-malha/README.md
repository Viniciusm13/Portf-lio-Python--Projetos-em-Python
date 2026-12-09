# Associação de rastros GPS à rede

Entrada parametrizada para a operação Snap Tracks do fluxo original. Cada viagem é identificada por um campo de agrupamento. A rede deve ter identificador de trecho e nós de origem e destino. A preparação temporal é feita no arquivo de camada.

## Execução

Use o Python do ArcGIS Pro com GeoAnalytics Desktop. Execute python associar.py pontos.lyrx vias.gpkg CAMINHO_DA_SAIDA. Informe os nomes de campos da sua rede pelas opções de linha de comando.

[Referência da ferramenta na documentação da Esri](https://pro.arcgis.com/en/pro-app/3.4/tool-reference/geoanalytics-desktop/snap-tracks.htm)

A rotina completa processar_rastros.py prepara a camada temporal, chama a ferramenta, verifica o resultado e limpa os temporários. Configure GIS_TEMP_GDB, GIS_RASTROS, GIS_VIAS, GIS_SAIDA e GIS_EPSG. A entrada usa ORIG_FID e ORIG_SEQ. A rede usa ROAD_ID, FROM_NODE, TO_NODE e oneway. Use uma saída nova. A execução exige ArcGIS Pro.

Para processar_rastros.py, os campos adicionais da entrada são LINHA_SENT e ORIG_LEN. O campo SNAP_DT é criado na cópia temporária.
