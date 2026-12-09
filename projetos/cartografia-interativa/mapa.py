import argparse
from pathlib import Path
import geopandas as gpd
import folium
from folium.plugins import FastMarkerCluster, HeatMap
from shapely.geometry import Point, box

parser = argparse.ArgumentParser(description="Mapa de eventos e zonas.")
parser.add_argument("--pontos", type=Path)
parser.add_argument("--zonas", type=Path)
parser.add_argument("--saida", type=Path, default=Path("mapa.html"))
args = parser.parse_args()
if bool(args.pontos) != bool(args.zonas):
    parser.error("Forneça pontos e zonas em conjunto.")
if args.pontos:
    pontos = gpd.read_file(args.pontos).to_crs(4326)
    zonas = gpd.read_file(args.zonas).to_crs(4326)
else:
    pontos = gpd.GeoDataFrame(geometry=[Point(.01,.01), Point(.02,.03), Point(.08,.08)], crs=4326)
    zonas = gpd.GeoDataFrame(geometry=[box(0,0,.05,.05), box(.05,.05,.1,.1)], crs=4326)
if zonas.empty or pontos.empty or not pontos.geom_type.eq("Point").all():
    parser.error("Informe zonas e pontos não vazios.")
# Apenas geometria e contagem agregada entram no HTML exportado.
indices = gpd.sjoin(pontos[["geometry"]], zonas[["geometry"]], predicate="intersects")["index_right"]
zonas = zonas[["geometry"]].copy()
zonas["eventos"] = zonas.index.map(indices.value_counts()).fillna(0).astype(int)
coords = list(zip(pontos.geometry.y, pontos.geometry.x))
mapa = folium.Map(tiles=None)
folium.GeoJson(zonas, name="Zonas", tooltip=folium.GeoJsonTooltip(fields=["eventos"])).add_to(mapa)
FastMarkerCluster(coords, name="Pontos").add_to(mapa)
HeatMap(coords, name="Densidade", show=False).add_to(mapa)
x1, y1, x2, y2 = zonas.total_bounds
mapa.fit_bounds([[y1,x1],[y2,x2]])
folium.LayerControl().add_to(mapa)
mapa.save(str(args.saida))
