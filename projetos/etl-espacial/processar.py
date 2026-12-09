import argparse
from pathlib import Path
import geopandas as gpd
from shapely.geometry import Polygon, box

parser = argparse.ArgumentParser(description="Valida, reprojeta e mede polígonos.")
parser.add_argument("--entrada", type=Path)
parser.add_argument("--crs-metrico", default="EPSG:3857")
parser.add_argument("--saida", type=Path, default=Path("resultado.gpkg"))
args = parser.parse_args()
if args.saida.exists():
    parser.error("Indique uma saída nova.")
if args.entrada:
    dados = gpd.read_file(args.entrada)
else:
    dados = gpd.GeoDataFrame({"codigo":["A","B"]}, geometry=[
        box(0,0,.01,.01), Polygon([(.02,0),(.03,.01),(.02,.01),(.03,0),(.02,0)])], crs=4326)
if dados.crs is None:
    parser.error("A camada precisa ter CRS definido.")
dados = dados.to_crs(args.crs_metrico)
if not dados.crs.is_projected or dados.crs.axis_info[0].unit_conversion_factor != 1:
    parser.error("Escolha um sistema projetado em metros.")
dados.geometry = dados.geometry.make_valid()
partes = dados.explode(index_parts=False, ignore_index=True)
poligonos = partes.loc[partes.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
if poligonos.empty:
    parser.error("Nenhum polígono válido.")
poligonos["area_m2"] = poligonos.area
poligonos.to_file(args.saida, layer="poligonos", index=False)
print(f"{len(poligonos)} polígonos exportados.")
