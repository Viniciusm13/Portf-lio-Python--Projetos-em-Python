import argparse
from pathlib import Path
import geopandas as gpd
from shapely.geometry import Point

parser = argparse.ArgumentParser(description="Converte trechos em nós e arestas.")
parser.add_argument("arquivo", type=Path)
parser.add_argument("saida", type=Path)
parser.add_argument("--crs-metrico", help="CRS projetado em metros adequado à área")
parser.add_argument("--campo-sentido", help="1 = ida, -1 = volta, 0 = ambos")
args = parser.parse_args()
gdf = gpd.read_file(args.arquivo).explode(index_parts=True).reset_index(drop=True)
if args.crs_metrico:
    gdf = gdf.to_crs(args.crs_metrico)
if gdf.crs is None or not gdf.crs.is_projected or gdf.crs.axis_info[0].unit_conversion_factor != 1:
    parser.error("Informe um CRS projetado em metros.")
if args.saida.exists():
    parser.error("Escolha um arquivo de saída novo.")
if gdf.empty or not gdf.geometry.geom_type.isin(["LineString"]).all():
    parser.error("A entrada deve conter trechos de linha válidos.")
lista_pontos = []
arestas_data = []

for idx, row in gdf.iterrows():
    linha = row.geometry
    if linha.is_empty:
        continue

    pt_inicio = Point(linha.coords[0])
    pt_fim = Point(linha.coords[-1])

    lista_pontos.append(pt_inicio)
    lista_pontos.append(pt_fim)

    atributos = {col: row[col] for col in gdf.columns if col != "geometry"}
    dist_km = linha.length / 1000.0

    aresta = {
        "geometry": linha,
        "pt_inicio": pt_inicio,
        "pt_fim": pt_fim,
        "dist_km": dist_km
    }
    aresta.update(atributos)
    arestas_data.append(aresta)

# ============================
# 3) CRIAR NÓS (SEM DUPLICADOS)
# ============================

gdf_nos = gpd.GeoDataFrame(geometry=lista_pontos, crs=gdf.crs)
gdf_nos["x"] = gdf_nos.geometry.x
gdf_nos["y"] = gdf_nos.geometry.y
gdf_nos.drop_duplicates(subset=["x", "y"], inplace=True)
gdf_nos.reset_index(drop=True, inplace=True)
gdf_nos["id_no"] = gdf_nos.index
gdf_nos.drop(columns=["x", "y"], inplace=True)

# ============================
# 4) CRIAR ARESTAS COM IDs E COORDENADAS
# ============================

arestas_finais = []
sindex = gdf_nos.sindex

for a in arestas_data:
    pt_inicio = a["pt_inicio"]
    pt_fim = a["pt_fim"]

    idx_ini = list(sindex.query(pt_inicio, predicate="intersects"))
    idx_fim = list(sindex.query(pt_fim, predicate="intersects"))

    if len(idx_ini) == 1 and len(idx_fim) == 1:
        id_origem = idx_ini[0]
        id_destino = idx_fim[0]

        nova = {k: v for k, v in a.items() if k not in ["pt_inicio", "pt_fim"]}
        nova["id_noOrig"] = id_origem
        nova["id_noDest"] = id_destino

        geom_o = gdf_nos.loc[id_origem, "geometry"]
        geom_d = gdf_nos.loc[id_destino, "geometry"]

        nova["coordXNoI"] = geom_o.x
        nova["coordYNoI"] = geom_o.y
        nova["coordXNoF"] = geom_d.x
        nova["coordYNoF"] = geom_d.y

        arestas_finais.append(nova)

gdf_arestas = gpd.GeoDataFrame(arestas_finais, geometry="geometry", crs=gdf.crs)

# ============================

if args.campo_sentido:
    direcao = gdf_arestas[args.campo_sentido]
    if not direcao.isin([-1, 0, 1]).all():
        parser.error("Valor de sentido desconhecido.")
    ida = gdf_arestas[direcao.isin([0, 1])].copy()
    volta = gdf_arestas[direcao.isin([0, -1])].copy()
    for inicio, fim in [("id_noOrig", "id_noDest"), ("coordXNoI", "coordXNoF"), ("coordYNoI", "coordYNoF")]:
        volta[[inicio, fim]] = volta[[fim, inicio]].to_numpy()
    volta.geometry = volta.geometry.reverse()
    import pandas as pd
    gdf_arestas = pd.concat([ida, volta], ignore_index=True)
gdf_nos.to_file(args.saida, layer="nos", driver="GPKG", index=True)
gdf_arestas.to_file(args.saida, layer="arestas", driver="GPKG", index=False)
