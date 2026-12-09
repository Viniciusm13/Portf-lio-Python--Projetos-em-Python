# Publicação de camadas e estilos

Importação de dados via GDAL/PostGIS e publicação de shapefiles e SLD via REST. O utilitário de importação e a publicação de ZIP são entradas independentes.

## Execução

Para importar, use python importar_postgis.py arquivo.gpkg servico camada. Para publicar em GeoServer, configure GEOSERVER_URL, GEOSERVER_WORKSPACE, GEOSERVER_USER, GEOSERVER_PASSWORD, GIS_SHAPES e GIS_ESTILOS no ambiente. Execute python publicar.py. GIS_SUBSTITUIR=1 habilita substituição de datastore e camada existentes.
