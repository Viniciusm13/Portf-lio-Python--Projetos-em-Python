from __future__ import annotations

import io
import json
import math
import os
import tempfile
import threading
import time
import webbrowser
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import dash_ag_grid as dag
import dash_leaflet as dl
import geopandas as gpd
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pyogrio
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash_extensions.javascript import assign


# =============================================================================
# CONFIGURAÇÃO — ALTERE SOMENTE ESTAS DUAS LINHAS
# =============================================================================

GDB_PATH = os.getenv("GIS_ARQUIVO", str(Path(__file__).with_name("areas.geojson")))

LAYER_NAME = os.getenv("GIS_CAMADA", "areas")


# =============================================================================
# CAMPOS DA FEATURE CLASS
# =============================================================================

ID_FIELD = "area_id"
AREA_NAME_FIELD = "nome"
REG_FIELD = "reg"
UF_FIELD = "uf"
MUN_FIELD = "municipio"
UNITS_FIELD = "unidades"
CLASS_FIELD = "mix_classe"

STAGE_FIELDS: list[tuple[str, str]] = [
    ("Projeto", "etapa_1"),
    ("Planejamento", "etapa_2"),
    ("Consulta", "etapa_3"),
    ("Reserva", "etapa_4"),
    ("Preparo", "etapa_5"),
    ("Entrega", "etapa_6"),
    ("Operação", "etapa_7"),
]

COMMON_TABLE_FIELDS = [
    ID_FIELD,
    AREA_NAME_FIELD,
    "categoria",
    "tipo",
    "ponto",
    MUN_FIELD,
    "cod_local",
    UF_FIELD,
    REG_FIELD,
    "origem",
    "sts",
    UNITS_FIELD,
    CLASS_FIELD,
]

CLASS_MIX_FIELDS = [
    "mix_ab1",
    "mix_b2",
    "mix_c1",
    "mix_c2",
    "mix_de",
    "mix_ttl",
    "mix_classe_gp",
    "mix_base",
    "mix_amostra",
    "mix_metodo",
    "mix_dt",
]

# Campos usados para calcular o mix real do gráfico. Para uma ou várias áreas,
# cada coluna é somada e dividida pelo total agregado de mix_ttl.
CLASS_MIX_VALUE_FIELDS: dict[str, str] = {
    "AB1": "mix_ab1",
    "B2": "mix_b2",
    "C1": "mix_c1",
    "C2": "mix_c2",
    "DE": "mix_de",
}
CLASS_MIX_TOTAL_FIELD = "mix_ttl"

RISK_MIX_FIELDS = [
    "risco_baixo",
    "risco_medio",
    "risco_alto",
    "risco_ttl",
    "risco_risco",
    "risco_risco_gp",
    "risco_metodo",
    "risco_dt",
]

FIELD_ALIASES = {
    ID_FIELD: "ID da área",
    AREA_NAME_FIELD: "Área",
    "categoria": "Categoria da área",
    "tipo": "Tipo de Área",
    "ponto": "Ponto de referência",
    MUN_FIELD: "Município",
    "cod_local": "Código Município",
    UF_FIELD: "UF",
    REG_FIELD: "Regional",
    "origem": "Origem",
    "sts": "Status",
    UNITS_FIELD: "Total de unidades",
    CLASS_FIELD: "Classe Predominante",
    "mix_ab1": "Classe AB1",
    "mix_b2": "Classe B2",
    "mix_c1": "Classe C1",
    "mix_c2": "Classe C2",
    "mix_de": "Classe DE",
    "mix_ttl": "Total Classe",
    "mix_classe_gp": "Grupo de Classe",
    "mix_base": "Base da amostra",
    "mix_amostra": "Amostra",
    "mix_metodo": "Método Classe",
    "mix_dt": "Data Classe",
    "risco_baixo": "Risco Baixo",
    "risco_medio": "Risco Médio",
    "risco_alto": "Risco Alto",
    "risco_ttl": "Total Risco",
    "risco_risco": "Risco Predominante",
    "risco_risco_gp": "Grupo de Risco",
    "risco_metodo": "Método Risco",
    "risco_dt": "Data Risco",
}


# =============================================================================
# APARÊNCIA E COMPORTAMENTO
# =============================================================================

# Cores das classes. Basta trocar os HEX quando você definir a paleta final.
# Paleta do gráfico em preto/vermelho/branco. O mapa mantém sua paleta original.
CLASS_COLORS = {
    "AB1": "#FFFFFF",
    "B2": "#8FD4CA",
    "C1": "#48A9A6",
    "C2": "#126E74",
    "DE": "#125258",
}

DEFAULT_CLASS_COLOR = "#B8B8B8"

COLOR_RED = "#126E74"
COLOR_RED_BRIGHT = "#42B2AD"
COLOR_BG = "#07090D"
COLOR_TEXT = "#F4F7FB"
COLOR_MUTED = "#9099A8"

# Tile escuro do CARTO. Necessita internet.
TILE_URL = "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
TILE_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> '
    'contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
)

# Simplificação visual no CRS métrico original. Não altera a GDB.
MAP_SIMPLIFY_TOLERANCE_METERS = 2.0

# Configuração do agrupamento dos pontos representativos dos polígonos.
CLUSTER_RADIUS_PIXELS = 58
CLUSTER_MAX_ZOOM = 14

# Caso ainda existam áreas com TESTE no nome e você queira excluí-las por código,
# mude para True. Como você informou que apagou essas áreas, permanece False.
EXCLUDE_TEST_AREAS = False

EXPORT_GEOMETRY_DIAGNOSTIC = False

HOST = "127.0.0.1"
PORT = 8050
DEBUG = False
OPEN_BROWSER_AUTOMATICALLY = False


# =============================================================================
# MODELO E CAMPOS INTERNOS
# =============================================================================


@dataclass(frozen=True)
class DashboardFields:
    id: str
    area_name: str
    reg: str
    uf: str
    mun: str
    unidades: str
    classe: str
    stages: tuple[tuple[str, str], ...]


FIELDS = DashboardFields(
    id=ID_FIELD,
    area_name=AREA_NAME_FIELD,
    reg=REG_FIELD,
    uf=UF_FIELD,
    mun=MUN_FIELD,
    unidades=UNITS_FIELD,
    classe=CLASS_FIELD,
    stages=tuple(STAGE_FIELDS),
)

INTERNAL_ID = "__dash_fid__"
INTERNAL_STAGE = "__etapa_atual__"
INTERNAL_LAT = "__rep_lat__"
INTERNAL_LON = "__rep_lon__"


# =============================================================================
# FUNÇÕES DE CARGA E PREPARAÇÃO
# =============================================================================


def print_banner(message: str) -> None:
    line = "=" * 88
    print(f"\n{line}\n {message}\n{line}")


def list_gdb_layers(gdb_path: str) -> list[str]:
    try:
        layers = pyogrio.list_layers(gdb_path)
        return [str(row[0]) for row in layers]
    except Exception:
        return []


def load_feature_class(gdb_path: str, layer_name: str) -> gpd.GeoDataFrame:
    if not Path(gdb_path).exists():
        raise FileNotFoundError(
            f"A Geodatabase não foi encontrada:\n{gdb_path}\n\n"
            "Corrija GDB_PATH no início do app.py."
        )

    available_layers = list_gdb_layers(gdb_path)
    if available_layers and layer_name not in available_layers:
        formatted = "\n - ".join(available_layers)
        raise ValueError(
            f"A camada '{layer_name}' não existe em {gdb_path}.\n\n"
            f"Camadas disponíveis:\n - {formatted}\n\n"
            "Corrija LAYER_NAME no início do app.py."
        )

    print_banner("CARREGANDO FEATURE CLASS DA GEODATABASE")
    print(f" GDB: {gdb_path}")
    print(f" Feature Class: {layer_name}")

    try:
        gdf = gpd.read_file(gdb_path, layer=layer_name, engine="pyogrio")
    except Exception as exc:
        raise RuntimeError(
            "Não foi possível ler a Feature Class com GeoPandas/Pyogrio. "
            "Confirme se o ambiente possui GDAL com suporte ao driver OpenFileGDB.\n\n"
            f"Erro original:\n{exc}"
        ) from exc

    if gdf.empty:
        raise ValueError("A Feature Class foi carregada, mas não possui registros.")
    if gdf.crs is None:
        raise ValueError("A Feature Class não possui sistema de coordenadas definido.")

    print(f" Registros carregados: {len(gdf):,}")
    print(f" CRS original: {gdf.crs}")
    return gdf


def validate_required_fields(gdf: gpd.GeoDataFrame) -> None:
    required = {
        FIELDS.id,
        FIELDS.area_name,
        FIELDS.reg,
        FIELDS.uf,
        FIELDS.mun,
        FIELDS.unidades,
        FIELDS.classe,
        CLASS_MIX_TOTAL_FIELD,
        *CLASS_MIX_VALUE_FIELDS.values(),
        *(field for _, field in FIELDS.stages),
    }
    missing = sorted(field for field in required if field not in gdf.columns)
    if missing:
        raise ValueError(
            "Os campos obrigatórios abaixo não existem na Feature Class:\n - "
            + "\n - ".join(missing)
        )


def normalize_text_columns(gdf: gpd.GeoDataFrame, fields: Iterable[str]) -> None:
    for field in fields:
        if field not in gdf.columns:
            continue
        gdf[field] = (
            gdf[field]
            .astype("string")
            .str.strip()
            .replace(
                {
                    "": pd.NA,
                    "<NA>": pd.NA,
                    "None": pd.NA,
                    "none": pd.NA,
                    "NULL": pd.NA,
                    "null": pd.NA,
                    "nan": pd.NA,
                    "NaN": pd.NA,
                }
            )
        )


def classify_current_stage(row: pd.Series) -> str | None:
    """Aplica a mesma regra criada no Experience Builder."""
    previous_fields: list[str] = []

    for label, field in FIELDS.stages:
        current = row[field]
        previous_values = [row[item] for item in previous_fields]

        if (
            not pd.isna(current)
            and float(current) == 0.0
            and all(
                not pd.isna(value) and float(value) == 1.0
                for value in previous_values
            )
        ):
            return label

        previous_fields.append(field)

    all_values = [row[field] for _, field in FIELDS.stages]
    if all(not pd.isna(value) and float(value) == 1.0 for value in all_values):
        return "CONCLUIDO"

    return None


def prepare_data(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    validate_required_fields(gdf)
    gdf = gdf.copy()
    original_count = len(gdf)

    if EXCLUDE_TEST_AREAS:
        mask_test = (
            gdf[FIELDS.area_name]
            .astype("string")
            .str.contains("teste", case=False, na=False)
        )
        if mask_test.any():
            print(f" Áreas TESTE excluídas: {int(mask_test.sum()):,}")
            gdf = gdf.loc[~mask_test].copy()

    gdf["__motivo_geometria__"] = pd.NA
    gdf["__tipo_geometria_original__"] = gdf.geometry.geom_type.astype("string")
    excluded_parts: list[pd.DataFrame] = []

    null_or_empty = gdf.geometry.isna() | gdf.geometry.is_empty
    if null_or_empty.any():
        excluded = gdf.loc[null_or_empty].copy()
        excluded["__motivo_geometria__"] = "GEOMETRIA_NULA_OU_VAZIA"
        excluded_parts.append(excluded)
        print(f" Geometrias nulas/vazias excluídas: {int(null_or_empty.sum()):,}")
    gdf = gdf.loc[~null_or_empty].copy()

    invalid_mask = ~gdf.geometry.is_valid
    if invalid_mask.any():
        print(f" Corrigindo geometrias inválidas: {int(invalid_mask.sum()):,}")
        try:
            gdf.loc[invalid_mask, "geometry"] = (
                gdf.loc[invalid_mask, "geometry"].make_valid()
            )
        except Exception as exc:
            print(f" Aviso: make_valid falhou; tentando buffer(0): {exc}")
            gdf.loc[invalid_mask, "geometry"] = (
                gdf.loc[invalid_mask, "geometry"].buffer(0)
            )

    gdf["__tipo_geometria_reparada__"] = gdf.geometry.geom_type.astype("string")

    polygon_mask = gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])
    if (~polygon_mask).any():
        excluded = gdf.loc[~polygon_mask].copy()
        excluded["__motivo_geometria__"] = "TIPO_NAO_POLIGONAL_APOS_REPARO"
        excluded_parts.append(excluded)
        print(f" Geometrias não poligonais excluídas: {int((~polygon_mask).sum()):,}")
        gdf = gdf.loc[polygon_mask].copy()

    final_bad = gdf.geometry.isna() | gdf.geometry.is_empty | ~gdf.geometry.is_valid
    if final_bad.any():
        excluded = gdf.loc[final_bad].copy()
        excluded["__motivo_geometria__"] = "GEOMETRIA_INVALIDA_APOS_REPARO"
        excluded_parts.append(excluded)
        print(f" Geometrias ainda inválidas excluídas: {int(final_bad.sum()):,}")
        gdf = gdf.loc[~final_bad].copy()

    if EXPORT_GEOMETRY_DIAGNOSTIC and excluded_parts:
        excluded_all = pd.concat(excluded_parts, ignore_index=True)
        diagnostic_fields = [
            field
            for field in [
                FIELDS.id,
                FIELDS.area_name,
                FIELDS.reg,
                FIELDS.uf,
                FIELDS.mun,
                FIELDS.classe,
                "__tipo_geometria_original__",
                "__tipo_geometria_reparada__",
                "__motivo_geometria__",
            ]
            if field in excluded_all.columns
        ]
        diagnostic_path = Path(__file__).resolve().with_name(
            "diagnostico_geometrias_excluidas.csv"
        )
        excluded_all[diagnostic_fields].to_csv(
            diagnostic_path,
            index=False,
            sep=";",
            encoding="utf-8-sig",
        )
        print(f" Diagnóstico salvo em: {diagnostic_path}")

    normalize_text_columns(
        gdf,
        [FIELDS.id, FIELDS.area_name, FIELDS.reg, FIELDS.uf, FIELDS.mun, FIELDS.classe],
    )

    gdf[FIELDS.unidades] = pd.to_numeric(gdf[FIELDS.unidades], errors="coerce")

    # O gráfico usa os valores numéricos das colunas de mix, não a contagem da
    # classe predominante. Nulos são ignorados nas somas.
    for field in [*CLASS_MIX_VALUE_FIELDS.values(), CLASS_MIX_TOTAL_FIELD]:
        gdf[field] = pd.to_numeric(gdf[field], errors="coerce")

    for _, field in FIELDS.stages:
        gdf[field] = pd.to_numeric(gdf[field], errors="coerce")

    fallback_ids = pd.Series(gdf.index.astype(str), index=gdf.index, dtype="string")
    gdf[INTERNAL_ID] = (
        gdf[FIELDS.id].astype("string").fillna(fallback_ids).astype(str)
    )
    if gdf[INTERNAL_ID].duplicated().any():
        print(" Aviso: area_id possui duplicidades. Adicionando índice ao ID interno.")
        gdf[INTERNAL_ID] = gdf[INTERNAL_ID] + "_" + gdf.index.astype(str)

    gdf[INTERNAL_STAGE] = gdf.apply(classify_current_stage, axis=1)

    # representative_point garante um ponto dentro do polígono e é melhor que
    # centroide para polígonos côncavos. Calculado no CRS original.
    representative_points = gdf.geometry.representative_point()
    representative_gdf = gpd.GeoDataFrame(
        {INTERNAL_ID: gdf[INTERNAL_ID].values},
        geometry=representative_points,
        crs=gdf.crs,
        index=gdf.index,
    ).to_crs(4326)

    gdf[INTERNAL_LON] = representative_gdf.geometry.x
    gdf[INTERNAL_LAT] = representative_gdf.geometry.y

    if MAP_SIMPLIFY_TOLERANCE_METERS > 0:
        print(
            " Simplificando geometrias para o mapa em "
            f"{MAP_SIMPLIFY_TOLERANCE_METERS:g} metro(s)..."
        )
        gdf["geometry"] = gdf.geometry.simplify(
            MAP_SIMPLIFY_TOLERANCE_METERS,
            preserve_topology=True,
        )

    gdf = gdf.to_crs(4326)
    gdf = gdf.drop(
        columns=[
            "__motivo_geometria__",
            "__tipo_geometria_original__",
            "__tipo_geometria_reparada__",
        ],
        errors="ignore",
    )

    print_banner("DADOS PREPARADOS")
    print(f" Registros originais: {original_count:,}")
    print(f" Registros finais usados no painel: {len(gdf):,}")
    print(f" Quantidades válidas: {gdf[FIELDS.unidades].notna().sum():,}")
    print(f" Classes válidas: {gdf[FIELDS.classe].notna().sum():,}")
    print("\n Contagem por classe:")
    print(gdf[FIELDS.classe].value_counts(dropna=False).to_string())
    print("\n Etapas classificadas:")
    print(gdf[INTERNAL_STAGE].value_counts(dropna=False).to_string())
    return gdf


# =============================================================================
# FUNÇÕES AUXILIARES
# =============================================================================


def unique_options(series: pd.Series) -> list[dict[str, str]]:
    values = sorted(series.dropna().astype(str).unique().tolist())
    return [{"label": value, "value": value} for value in values]


def existing_fields(*groups: Iterable[str]) -> list[str]:
    result: list[str] = []
    for group in groups:
        for field in group:
            if field in DATA.columns and field not in result:
                result.append(field)
            elif field not in DATA.columns:
                print(f" Aviso: campo de tabela não encontrado e ignorado: {field}")
    if INTERNAL_ID not in result:
        result.append(INTERNAL_ID)
    return result


def safe_value(value: Any) -> Any:
    if value is pd.NA or value is None:
        return None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return None if math.isnan(float(value)) else float(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def dataframe_records(df: pd.DataFrame, fields: list[str]) -> list[dict[str, Any]]:
    available = [field for field in fields if field in df.columns]
    records = df[available].replace({pd.NA: None, np.nan: None}).to_dict("records")
    return [
        {key: safe_value(value) for key, value in row.items()}
        for row in records
    ]


def display_alias(field: str) -> str:
    return FIELD_ALIASES.get(field, field.replace("_", " ").title())


def format_integer(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value):,.0f}".replace(",", ".")


def filter_base_data(
    reg: str | None,
    uf: str | None,
    mun: str | None,
    area_id: str | None,
) -> gpd.GeoDataFrame:
    df = DATA
    if reg:
        df = df[df[FIELDS.reg] == reg]
    if uf:
        df = df[df[FIELDS.uf] == uf]
    if mun:
        df = df[df[FIELDS.mun] == mun]
    if area_id:
        df = df[df[FIELDS.id] == area_id]
    return df


def apply_interactions(
    df: gpd.GeoDataFrame,
    selected_class: str | None,
    selected_ids: list[str] | None,
) -> gpd.GeoDataFrame:
    result = df
    if selected_class:
        result = result[result[FIELDS.classe] == selected_class]
    if selected_ids:
        selected_set = {str(item) for item in selected_ids}
        result = result[result[INTERNAL_ID].isin(selected_set)]
    return result


def bounds_for_df(df: gpd.GeoDataFrame) -> list[list[float]]:
    if df.empty:
        return NATIONAL_BOUNDS
    minx, miny, maxx, maxy = df.total_bounds
    if not all(np.isfinite([minx, miny, maxx, maxy])):
        return NATIONAL_BOUNDS
    if minx == maxx:
        minx -= 0.01
        maxx += 0.01
    if miny == maxy:
        miny -= 0.01
        maxy += 0.01
    return [[float(miny), float(minx)], [float(maxy), float(maxx)]]


def viewport_for_bounds(bounds: list[list[float]]) -> dict[str, Any]:
    """Move o mapa dinamicamente para os limites informados.

    Em dash-leaflet 1.1.3, ``bounds`` no componente Map define apenas os
    limites iniciais. Para movimentar um mapa já renderizado é necessário
    atualizar a propriedade ``viewport``.
    """
    return {
        "bounds": bounds,
        "transition": "fitBounds",
        "options": {
            "padding": [42, 42],
            "animate": True,
            "duration": 0.45,
        },
    }


def map_bounds_for_selection(
    base_df: gpd.GeoDataFrame,
    target_df: gpd.GeoDataFrame,
    selected_ids: list[str],
) -> list[list[float]]:
    """Enquadra uma ou várias áreas selecionadas na tabela ou no mapa."""

    if selected_ids:
        selected_set = {str(item) for item in selected_ids}
        selected_df = base_df[base_df[INTERNAL_ID].isin(selected_set)]
        if not selected_df.empty:
            return bounds_for_df(selected_df)

    return bounds_for_df(target_df if not target_df.empty else base_df)


def map_properties(row: pd.Series) -> dict[str, Any]:
    stage = row.get(INTERNAL_STAGE)
    stage_label = "CONCLUÍDO" if stage == "CONCLUIDO" else (stage or "SEM CLASSIFICAÇÃO")
    return {
        INTERNAL_ID: str(row.get(INTERNAL_ID)),
        FIELDS.area_name: safe_value(row.get(FIELDS.area_name)),
        FIELDS.reg: safe_value(row.get(FIELDS.reg)),
        FIELDS.uf: safe_value(row.get(FIELDS.uf)),
        FIELDS.mun: safe_value(row.get(FIELDS.mun)),
        FIELDS.unidades: safe_value(row.get(FIELDS.unidades)),
        FIELDS.classe: safe_value(row.get(FIELDS.classe)),
        "etapa_atual": stage_label,
    }


def polygon_geojson(df: gpd.GeoDataFrame) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        features.append(
            {
                "type": "Feature",
                "id": str(row[INTERNAL_ID]),
                "properties": map_properties(row),
                "geometry": row.geometry.__geo_interface__,
            }
        )
    return {"type": "FeatureCollection", "features": features}


def point_geojson(df: gpd.GeoDataFrame) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        lon = row.get(INTERNAL_LON)
        lat = row.get(INTERNAL_LAT)
        if pd.isna(lon) or pd.isna(lat):
            continue
        features.append(
            {
                "type": "Feature",
                "id": str(row[INTERNAL_ID]),
                "properties": map_properties(row),
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(lon), float(lat)],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def selected_polygon_geojson(
    base_df: gpd.GeoDataFrame,
    selected_ids: list[str],
) -> dict[str, Any]:
    if not selected_ids:
        return {"type": "FeatureCollection", "features": []}
    selected = base_df[
        base_df[INTERNAL_ID].isin({str(item) for item in selected_ids})
    ]
    return polygon_geojson(selected)


# =============================================================================
# CARGA GLOBAL
# =============================================================================


RAW_DATA = load_feature_class(GDB_PATH, LAYER_NAME)
DATA = prepare_data(RAW_DATA)

CLASS_TABLE_FIELDS = existing_fields(COMMON_TABLE_FIELDS, CLASS_MIX_FIELDS)
RISK_TABLE_FIELDS = existing_fields(COMMON_TABLE_FIELDS, RISK_MIX_FIELDS)

_minx, _miny, _maxx, _maxy = DATA.total_bounds
NATIONAL_BOUNDS = [[float(_miny), float(_minx)], [float(_maxy), float(_maxx)]]
MAP_CENTER = [float((_miny + _maxy) / 2), float((_minx + _maxx) / 2)]


# =============================================================================
# MAPA LEAFLET
# =============================================================================


POINT_TO_LAYER = assign(
    """
    function(feature, latlng){
        return L.circleMarker(latlng, {
            radius: 4.5,
            color: '#FFD4D8',
            weight: 1,
            opacity: 0.95,
            fillColor: '#E30613',
            fillOpacity: 0.92,
            className: 'area-centroid-marker'
        });
    }
    """
)


POLYGON_STYLE = assign(
    """
function(feature, context){
    const hideout = context.hideout || {};
    const selectedId = hideout.selectedId;
    const selectedClass = hideout.selectedClass;
    const properties = feature.properties || {};
    const featureId = String(
        feature.id !== undefined && feature.id !== null
            ? feature.id
            : properties['__dash_fid__']
    );
    const featureClass = properties['mix_classe'];

    if (selectedId !== undefined && selectedId !== null) {
        if (featureId === String(selectedId)) {
            return {
                color: '#FFFFFF',
                weight: 3.2,
                opacity: 1.0,
                fillColor: '#FF3443',
                fillOpacity: 0.72
            };
        }
        return {
            color: '#FF6975',
            weight: 0.9,
            opacity: 0.0,
            fillColor: '#E30613',
            fillOpacity: 0.0
        };
    }

    if (
        selectedClass !== undefined && selectedClass !== null &&
        String(featureClass) !== String(selectedClass)
    ) {
        return {
            color: '#FF6975',
            weight: 0.9,
            opacity: 0.0,
            fillColor: '#E30613',
            fillOpacity: 0.0
        };
    }

    return {
        color: '#FF6975',
        weight: 0.9,
        opacity: 0.95,
        fillColor: '#E30613',
        fillOpacity: 0.42
    };
}
"""
)


def build_map_component() -> dl.Map:
    return dl.Map(
        id="geo-map",
        center=MAP_CENTER,
        bounds=NATIONAL_BOUNDS,
        boundsOptions={
            "padding": [42, 42],
            "maxZoom": 17,
            "animate": True,
            "duration": 0.45,
        },
        minZoom=3,
        maxZoom=19,
        zoomControl=True,
        scrollWheelZoom=True,
        preferCanvas=True,
        trackViewport=True,
        className="leaflet-dashboard-map",
        style={"height": "100%", "width": "100%"},
        children=[
            dl.TileLayer(
                url=TILE_URL,
                attribution=TILE_ATTRIBUTION,
                maxZoom=20,
            ),
            dl.Pane(
                id="polygon-pane",
                name="polygon-pane",
                style={"zIndex": 420},
                children=dl.GeoJSON(
                    id="area-polygons",
                    data={"type": "FeatureCollection", "features": []},
                    pane="polygon-pane",
                    interactive=True,
                    bubblingMouseEvents=False,
                    zoomToBoundsOnClick=False,
                    hideout={"selectedId": None, "selectedClass": None},
                    style=POLYGON_STYLE,
                    hoverStyle={
                        "color": "#FFFFFF",
                        "weight": 2.2,
                        "fillColor": COLOR_RED_BRIGHT,
                        "fillOpacity": 0.68,
                    },
                ),
            ),
            dl.Pane(
                id="cluster-pane",
                name="cluster-pane",
                style={"zIndex": 520},
                children=dl.GeoJSON(
                    id="area-clusters",
                    data={"type": "FeatureCollection", "features": []},
                    pane="cluster-pane",
                    interactive=True,
                    bubblingMouseEvents=False,
                    cluster=True,
                    zoomToBoundsOnClick=True,
                    spiderfyOnMaxZoom=True,
                    pointToLayer=POINT_TO_LAYER,
                    superClusterOptions={
                        "radius": CLUSTER_RADIUS_PIXELS,
                        "maxZoom": CLUSTER_MAX_ZOOM,
                        "minPoints": 2,
                    },
                ),
            ),
            dl.Pane(
                name="selected-pane",
                style={"zIndex": 610},
                children=dl.GeoJSON(
                    id="selected-polygons",
                    data={"type": "FeatureCollection", "features": []},
                    pane="selected-pane",
                    # Overlay desativado; a camada original recebe o destaque.
                    interactive=False,
                    bubblingMouseEvents=False,
                    style={
                        "color": "#FFFFFF",
                        "weight": 3.2,
                        "opacity": 1.0,
                        "fillColor": "#42B2AD",
                        "fillOpacity": 0.72,
                    },
                ),
            ),
            dl.EasyButton(
                id="map-home",
                icon='<span class="map-home-glyph" aria-hidden="true">⌂</span>',
                title="Voltar à visualização inicial",
            ),
            dl.ScaleControl(position="bottomleft", imperial=False),
            dl.FullScreenControl(
                position="topleft",
                title="Tela cheia",
                titleCancel="Sair da tela cheia",
                content='<span class="map-fullscreen-glyph" aria-hidden="true">⛶</span>',
            ),
        ],
    )


# =============================================================================
# GRÁFICO
# =============================================================================


def empty_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font={"color": COLOR_MUTED, "size": 14},
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return fig


def aggregate_class_mix(
    df: pd.DataFrame,
) -> tuple[list[str], list[float], list[float], str | None, float]:
    """Agrega o mix de classe de uma ou várias áreas.

    As colunas AB1, B2, C1, C2 e DE são somadas. Os percentuais são calculados
    sobre a soma de mix_ttl. Caso o total esteja vazio ou zerado, a função usa
    a soma das cinco classes como denominador de segurança.
    """

    labels = list(CLASS_MIX_VALUE_FIELDS)
    values: list[float] = []

    for label in labels:
        field = CLASS_MIX_VALUE_FIELDS[label]
        total = pd.to_numeric(df[field], errors="coerce").sum(min_count=1)
        value = 0.0 if pd.isna(total) else max(float(total), 0.0)
        values.append(value)

    declared_total = pd.to_numeric(
        df[CLASS_MIX_TOTAL_FIELD],
        errors="coerce",
    ).sum(min_count=1)

    class_sum = float(sum(values))
    if pd.isna(declared_total) or float(declared_total) <= 0:
        denominator = class_sum
    else:
        denominator = float(declared_total)

    if denominator > 0:
        percentages = [(value / denominator) * 100.0 for value in values]
    else:
        percentages = [0.0 for _ in values]

    if values and max(values) > 0:
        dominant_index = int(np.argmax(values))
        dominant_class = labels[dominant_index]
        dominant_percentage = percentages[dominant_index]
    else:
        dominant_class = None
        dominant_percentage = 0.0

    return labels, values, percentages, dominant_class, dominant_percentage


def make_class_chart(df: pd.DataFrame, selected_class: str | None) -> go.Figure:
    labels, values, percentages, dominant_class, dominant_percentage = (
        aggregate_class_mix(df)
    )

    if not values or sum(values) <= 0:
        return empty_figure("Nenhum valor de mix de classe para os filtros atuais.")

    colors = [CLASS_COLORS.get(label, DEFAULT_CLASS_COLOR) for label in labels]
    if selected_class:
        display_colors = [
            color if label == selected_class else "rgba(255,255,255,0.16)"
            for label, color in zip(labels, colors)
        ]
    else:
        display_colors = colors

    # Textos prontos evitam o NaN que algumas combinações de Dash/Plotly
    # apresentavam ao serializar customdata no hover do gráfico de pizza.
    display_text = [
        f"<b>{label}</b><br>{percentage:.1f}%"
        for label, percentage in zip(labels, percentages)
    ]
    hover_text = [
        (
            f"<b>{label}</b><br>"
            f"Valor agregado: {format_integer(value)}<br>"
            f"Participação: {percentage:.2f}%"
        )
        for label, value, percentage in zip(labels, values, percentages)
    ]

    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.61,
            sort=False,
            direction="clockwise",
            marker={
                "colors": display_colors,
                "line": {"color": "#050505", "width": 2},
            },
            pull=[0.055 if selected_class == label else 0 for label in labels],
            text=display_text,
            textinfo="text",
            textposition="outside",
            textfont={"color": COLOR_TEXT, "size": 12},
            hovertext=hover_text,
            hovertemplate="%{hovertext}<extra></extra>",
            insidetextorientation="horizontal",
            automargin=True,
        )
    )

    if dominant_class:
        center_text = (
            f"<b>{dominant_class}</b><br>"
            "<span style='font-size:10px'>PREDOMINANTE</span><br>"
            f"<span style='font-size:12px'>{dominant_percentage:.1f}%</span>"
        )
    else:
        center_text = (
            "<b>SEM DADOS</b><br>"
            "<span style='font-size:10px'>MIX DE CLASSE</span>"
        )

    fig.add_annotation(
        text=center_text,
        x=0.5,
        y=0.5,
        showarrow=False,
        align="center",
        font={"color": COLOR_TEXT, "size": 17},
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin={"l": 46, "r": 46, "t": 34, "b": 34},
        showlegend=False,
        clickmode="event+select",
        uniformtext={"minsize": 10, "mode": "show"},
        uirevision="classe-estavel",
    )
    return fig


# =============================================================================
# COMPONENTES VISUAIS
# =============================================================================


def metric_card(title: str, value_id: str, subtitle: str, accent: str = "red") -> html.Div:
    return html.Div(
        className=f"metric-card metric-{accent}",
        children=[
            html.Div(title, className="metric-eyebrow"),
            html.Div("—", id=value_id, className="metric-value"),
            html.Div(subtitle, className="metric-subtitle"),
            html.Div(className="metric-glow"),
        ],
    )


def stage_card(label: str) -> html.Div:
    key = label.lower().replace("í", "i")
    return html.Div(
        className="stage-card",
        children=[
            html.Div(label, className="stage-label"),
            html.Div(
                className="stage-metric-block",
                children=[
                    html.Div("—", id=f"stage-{key}-areas", className="stage-value"),
                    html.Div("ÁREAS", className="stage-unit"),
                ],
            ),
            html.Div(className="stage-divider"),
            html.Div(
                className="stage-metric-block stage-unidades-block",
                children=[
                    html.Div("—", id=f"stage-{key}-unidades", className="stage-unidades-value"),
                    html.Div("UNIDADES", className="stage-unit"),
                ],
            ),
        ],
    )


def panel_header(title: str, eyebrow: str, right: Any | None = None) -> html.Div:
    children: list[Any] = [
        html.Div(
            [
                html.Div(eyebrow, className="panel-eyebrow"),
                html.H2(title, className="panel-title"),
            ]
        )
    ]
    if right is not None:
        children.append(right)
    return html.Div(children, className="panel-header")


def build_column_defs(fields: list[str]) -> list[dict[str, Any]]:
    definitions: list[dict[str, Any]] = []
    for field in fields:
        if field == INTERNAL_ID:
            continue
        definition: dict[str, Any] = {
            "field": field,
            "headerName": display_alias(field),
            "filter": True,
            "sortable": True,
            "resizable": True,
            "minWidth": 120,
            "tooltipField": field,
        }
        if field == FIELDS.unidades:
            definition.update(
                {
                    "type": "numericColumn",
                    "valueFormatter": {
                        "function": (
                            "params.value == null ? '' : d3.format(',.0f')(params.value)"
                        )
                    },
                    "minWidth": 135,
                }
            )
        elif field in {FIELDS.id, "area_id", "cod_local"}:
            definition.update({"minWidth": 105})
        elif field == FIELDS.area_name:
            definition.update({"minWidth": 220, "flex": 1})
        elif field == FIELDS.mun:
            definition.update({"minWidth": 170})
        definitions.append(definition)
    return definitions


GRID_THEME = {
    "function": (
        "themeQuartz.withParams({"
        "backgroundColor: '#080808',"
        "foregroundColor: '#F5F5F5',"
        "accentColor: '#E30613',"
        "headerTextColor: '#FFFFFF',"
        "headerBackgroundColor: '#141414',"
        "oddRowBackgroundColor: 'rgba(255,255,255,0.025)',"
        "rowHoverColor: 'rgba(227,6,19,0.14)',"
        "selectedRowBackgroundColor: 'rgba(227,6,19,0.24)',"
        "borderColor: 'rgba(255,255,255,0.11)',"
        "wrapperBorderRadius: '14px',"
        "fontFamily: 'Inter, Segoe UI, Arial, sans-serif',"
        "fontSize: 12,"
        "headerFontWeight: 700,"
        "rowHeight: 38,"
        "headerHeight: 42"
        "})"
    )
}


def data_grid(grid_id: str, fields: list[str]) -> dag.AgGrid:
    return dag.AgGrid(
        id=grid_id,
        columnDefs=build_column_defs(fields),
        rowData=[],
        defaultColDef={
            "filter": True,
            "floatingFilter": True,
            "sortable": True,
            "resizable": True,
        },
        dashGridOptions={
            "theme": GRID_THEME,
            "animateRows": False,
            "pagination": True,
            "paginationPageSize": 20,
            "paginationPageSizeSelector": [10, 20, 50, 100],
            "rowSelection": {
                "mode": "multiRow",
                "checkboxes": True,
                "headerCheckbox": True,
                "enableClickSelection": True,
                "selectAll": "filtered",
            },
            "getRowId": {"function": f"params.data.{INTERNAL_ID}"},
            "tooltipShowDelay": 350,
            "suppressCellFocus": False,
        },
        style={"height": "500px", "width": "100%"},
        className="dashboard-grid",
    )


def table_actions() -> html.Div:
    """Barra compacta de ações das tabelas operacionais."""
    return html.Div(
        className="table-actions",
        children=[
            html.Button(
                "Selecionar tudo",
                id="table-select-all",
                n_clicks=0,
                className="table-action-button",
                title="Selecionar todas as linhas visíveis após os filtros da tabela",
            ),
            html.Button(
                "Limpar seleção",
                id="table-clear-selection",
                n_clicks=0,
                className="table-action-button",
                title="Desmarcar todas as linhas selecionadas",
            ),
            html.Button(
                "Limpar filtros",
                id="table-clear-filters",
                n_clicks=0,
                className="table-action-button",
                title="Limpar todos os filtros digitados nas colunas",
            ),
            html.Div(
                className="export-action-wrap",
                children=[
                    html.Button(
                        "Exportar selecionados",
                        id="table-export-selected",
                        n_clicks=0,
                        disabled=True,
                        className="table-action-button table-export-button",
                        title="Exportar somente as linhas selecionadas",
                    ),
                    html.Div(
                        id="export-menu",
                        className="export-menu export-menu-hidden",
                        children=[
                            html.Div("EXPORTAR COMO", className="export-menu-title"),
                            dcc.Checklist(
                                id="export-options",
                                options=[
                                    {"label": "Tabela (.csv)", "value": "table"},
                                    {"label": "Geometria (.shp.zip)", "value": "geometry"},
                                ],
                                value=["table"],
                                inline=False,
                                className="export-options",
                                inputClassName="export-option-input",
                                labelClassName="export-option-label",
                            ),
                            html.Button(
                                "Baixar",
                                id="table-export-confirm",
                                n_clicks=0,
                                className="table-action-button export-confirm-button",
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )


def story_field(label: str, value: Any) -> html.Div:
    text = "—" if value is None or pd.isna(value) else str(value)
    return html.Div(
        className="story-field",
        children=[
            html.Div(label, className="story-field-label"),
            html.Div(text, className="story-field-value"),
        ],
    )


def stage_status(
    label: str,
    field: str,
    row: pd.Series,
    current_stage: str | None,
) -> tuple[str, str]:
    value = row.get(field)
    if pd.isna(value):
        return "SEM INFORMAÇÃO", "status-missing"
    if float(value) == 1.0:
        return "CONCLUÍDA", "status-done"
    if float(value) == 0.0 and current_stage == label:
        return "EM ANDAMENTO", "status-current"
    if float(value) == 0.0:
        return "PENDENTE", "status-pending"
    return "VALOR INVÁLIDO", "status-invalid"


def build_story(base_df: gpd.GeoDataFrame, selected_ids: list[str]) -> list[Any]:
    if not selected_ids:
        return [
            html.Div("◎", className="story-empty-icon"),
            html.Div("Selecione uma área no mapa", className="story-empty-title"),
            html.Div(
                "Clique em um polígono ou em um ponto individual do cluster para "
                "consultar os atributos e a jornada da esteira.",
                className="story-empty-text",
            ),
        ]

    selected = base_df[
        base_df[INTERNAL_ID].isin({str(item) for item in selected_ids})
    ]

    if selected.empty:
        return [
            html.Div("◌", className="story-empty-icon"),
            html.Div("Seleção fora do recorte atual", className="story-empty-title"),
        ]

    if len(selected) > 1:
        total_unidades = selected[FIELDS.unidades].sum(min_count=1)
        class_text = ", ".join(
            selected[FIELDS.classe].dropna().astype(str).value_counts().index.tolist()
        )
        return [
            html.Div(
                className="story-heading",
                children=[
                    html.Div(
                        f"{len(selected):,} áreas selecionadas".replace(",", "."),
                        className="story-area-name",
                    ),
                    html.Div("SELEÇÃO MÚLTIPLA", className="story-status-chip"),
                ],
            ),
            html.Div(
                className="story-fields-grid story-fields-summary",
                children=[
                    story_field("Áreas", format_integer(len(selected))),
                    story_field("Total de unidades", format_integer(total_unidades)),
                    story_field("Classes presentes", class_text or "—"),
                ],
            ),
            html.Div(
                "Selecione somente uma linha ou clique em um polígono para visualizar "
                "a jornada detalhada.",
                className="story-multiple-note",
            ),
        ]

    row = selected.iloc[0]
    current_stage = row.get(INTERNAL_STAGE)
    final_status = (
        "CONCLUÍDO"
        if current_stage == "CONCLUIDO"
        else (current_stage or "SEM CLASSIFICAÇÃO")
    )

    journey: list[Any] = []
    for label, field in FIELDS.stages:
        status_text, status_class = stage_status(label, field, row, current_stage)
        journey.append(
            html.Div(
                className=f"journey-step {status_class}",
                children=[
                    html.Div(className="journey-node"),
                    html.Div(label, className="journey-label"),
                    html.Div(status_text, className="journey-status"),
                ],
            )
        )

    completed = current_stage == "CONCLUIDO"
    journey.append(
        html.Div(
            className=(
                "journey-step status-done" if completed else "journey-step status-pending"
            ),
            children=[
                html.Div(className="journey-node"),
                html.Div("CONCLUÍDO", className="journey-label"),
                html.Div(
                    "FINALIZADO" if completed else "AGUARDANDO",
                    className="journey-status",
                ),
            ],
        )
    )

    area_title = row.get(FIELDS.area_name)
    if pd.isna(area_title) or not area_title:
        area_title = f"Área {row.get(FIELDS.id)}"

    return [
        html.Div(
            className="story-horizontal-layout",
            children=[
                html.Div(
                    className="story-info-column",
                    children=[
                        html.Div(
                            className="story-heading",
                            children=[
                                html.Div(str(area_title), className="story-area-name"),
                                html.Div(final_status, className="story-status-chip"),
                            ],
                        ),
                        html.Div(
                            className="story-fields-grid",
                            children=[
                                story_field("Regional", row.get(FIELDS.reg)),
                                story_field("UF", row.get(FIELDS.uf)),
                                story_field("Município", row.get(FIELDS.mun)),
                                story_field("Total de unidades", format_integer(row.get(FIELDS.unidades))),
                                story_field("Classe", row.get(FIELDS.classe)),
                                story_field("ID da área", row.get(FIELDS.id)),
                            ],
                        ),
                    ],
                ),
                html.Div(
                    className="story-journey-column",
                    children=[
                        html.Div("JORNADA DA ESTEIRA", className="journey-title"),
                        html.Div(journey, className="journey-list"),
                    ],
                ),
            ],
        )
    ]


# =============================================================================
# APLICAÇÃO DASH
# =============================================================================


app = Dash(
    __name__,
    title="Painel territorial",
    update_title="Atualizando painel...",
)
server = app.server

app.layout = html.Div(
    className="app-shell",
    children=[
        dcc.Location(id="app-url", refresh=True),
        dcc.Download(id="table-download"),
        dcc.Store(
            id="interaction-state",
            data={"selected_class": None, "selected_ids": []},
        ),
        # Estado exclusivo da seleção feita no mapa. Ele fica separado da
        # seleção da tabela para evitar que eventos automáticos do AG Grid
        # apaguem ou reapliquem o filtro espacial.
        dcc.Store(
            id="map-selection-state",
            data={
                "selected_id": None,
                "return_center": None,
                "return_zoom": None,
                "restore_view": False,
            },
        ),
        # Token usado para limpar filtros/seleções filhos da tabela quando
        # uma seleção espacial é iniciada ou encerrada.
        dcc.Store(id="child-reset-token", data=0),
        html.Div(className="ambient ambient-one"),
        html.Div(className="ambient ambient-two"),
        html.Header(
            className="topbar",
            children=[
                html.Div(
                    className="brand-block",
                    children=[
                        html.Div(
                            className="brand-orbit",
                            children=html.Div(className="brand-core"),
                        ),
                        html.Div(
                            [
                                html.Div("GEO ANALYTICS", className="brand-kicker"),
                                html.H1(
                                    "Painel territorial",
                                    className="brand-title",
                                ),
                            ]
                        ),
                    ],
                ),
                html.Div(
                    className="topbar-actions",
                    children=[
                        html.Div(
                            id="filter-context",
                            className="context-chip",
                            children="Visão nacional",
                        ),
                        html.Button(
                            [html.Span("↻", className="button-icon"), " LIMPAR PAINEL"],
                            id="reset-dashboard",
                            className="button-reset",
                            n_clicks=0,
                        ),
                    ],
                ),
            ],
        ),
        html.Main(
            className="dashboard-content",
            children=[
                html.Section(
                    className="filter-panel panel",
                    children=[
                        html.Div(
                            className="filter-intro",
                            children=[
                                html.Div("RECORTE TERRITORIAL", className="panel-eyebrow"),
                                html.Div("Filtros em cascata", className="filter-title"),
                            ],
                        ),
                        html.Div(
                            className="filter-grid",
                            children=[
                                html.Div(
                                    className="filter-field",
                                    children=[
                                        html.Label("REGIONAL"),
                                        dcc.Dropdown(
                                            id="filter-reg",
                                            options=unique_options(DATA[FIELDS.reg]),
                                            value=None,
                                            placeholder="Todas as regionais",
                                            clearable=True,
                                            searchable=True,
                                            className="filter-dropdown",
                                        ),
                                    ],
                                ),
                                html.Div(
                                    className="filter-field",
                                    children=[
                                        html.Label("UF"),
                                        dcc.Dropdown(
                                            id="filter-uf",
                                            options=unique_options(DATA[FIELDS.uf]),
                                            value=None,
                                            placeholder="Todas as UFs",
                                            clearable=True,
                                            searchable=True,
                                            className="filter-dropdown",
                                        ),
                                    ],
                                ),
                                html.Div(
                                    className="filter-field",
                                    children=[
                                        html.Label("MUNICÍPIO"),
                                        dcc.Dropdown(
                                            id="filter-mun",
                                            options=unique_options(DATA[FIELDS.mun]),
                                            value=None,
                                            placeholder="Todos os municípios",
                                            clearable=True,
                                            searchable=True,
                                            className="filter-dropdown",
                                        ),
                                    ],
                                ),
                                html.Div(
                                    className="filter-field",
                                    children=[
                                        html.Label("ID_EXP"),
                                        dcc.Dropdown(
                                            id="filter-id-exp",
                                            options=unique_options(DATA[FIELDS.id]),
                                            value=None,
                                            placeholder="Todos os ID_EXP",
                                            clearable=True,
                                            searchable=True,
                                            className="filter-dropdown",
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    ],
                ),
                html.Section(
                    className="metrics-layout",
                    children=[
                        html.Div(
                            className="primary-metrics",
                            children=[
                                metric_card(
                                    "TOTAL DE UNIDADES",
                                    "metric-unidades",
                                    "Soma de Quantidades válidas",
                                ),
                                metric_card(
                                    "TOTAL DE ÁREAS",
                                    "metric-areas",
                                    "Polígonos no recorte atual",
                                    "neutral",
                                ),
                            ],
                        ),
                        html.Div(
                            className="stage-strip",
                            children=[
                                stage_card("Projeto"),
                                stage_card("Planejamento"),
                                stage_card("Consulta"),
                                stage_card("Reserva"),
                                stage_card("Preparo"),
                                stage_card("Entrega"),
                                stage_card("Operação"),
                                stage_card("CONCLUÍDO"),
                            ],
                        ),
                    ],
                ),
                html.Section(
                    className="visual-top-grid",
                    children=[
                        html.Div(
                            className="panel map-panel",
                            children=[
                                panel_header(
                                    "Mapa das áreas",
                                    "VISÃO GEOESPACIAL",
                                    html.Div(
                                        "Clusters mostram a quantidade de áreas; aproxime para separar",
                                        className="panel-hint",
                                    ),
                                ),
                                html.Div(
                                    className="map-wrapper",
                                    children=build_map_component(),
                                ),
                            ],
                        ),
                        html.Div(
                            className="panel chart-panel",
                            children=[
                                panel_header("Mix de classe", "DISTRIBUIÇÃO DE RENDA"),
                                dcc.Loading(
                                    type="circle",
                                    color=COLOR_RED,
                                    children=dcc.Graph(
                                        id="class-chart",
                                        figure=make_class_chart(DATA, None),
                                        config={
                                            "displayModeBar": False,
                                            "responsive": True,
                                        },
                                        className="class-chart",
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
                html.Section(
                    className="panel story-panel story-panel-horizontal",
                    children=[
                        panel_header(
                            "Jornada da área",
                            "STORYTELLING",
                            html.Div(
                                "Clique em uma área para visualizar a jornada completa",
                                className="panel-hint",
                            ),
                        ),
                        html.Div(
                            id="story-content",
                            className="story-content",
                            children=build_story(DATA, []),
                        ),
                    ],
                ),
                html.Section(
                    className="panel table-panel",
                    children=[
                        panel_header(
                            "Detalhamento das áreas",
                            "DADOS OPERACIONAIS",
                            table_actions(),
                        ),
                        dcc.Tabs(
                            id="table-tabs",
                            value="tab-class",
                            className="dashboard-tabs",
                            parent_className="dashboard-tabs-parent",
                            children=[
                                dcc.Tab(
                                    label="MIX DE CLASSE",
                                    value="tab-class",
                                    className="dashboard-tab",
                                    selected_className="dashboard-tab-selected",
                                    children=[
                                        data_grid("grid-class", CLASS_TABLE_FIELDS)
                                    ],
                                ),
                                dcc.Tab(
                                    label="MIX DE RISCO",
                                    value="tab-risk",
                                    className="dashboard-tab",
                                    selected_className="dashboard-tab-selected",
                                    children=[
                                        data_grid("grid-risk", RISK_TABLE_FIELDS)
                                    ],
                                ),
                            ],
                        ),
                    ],
                ),
                html.Footer(
                    className="footer",
                    children=[
                        html.Span("Painel territorial"),
                        html.Span("•"),
                        html.Span(f"Fonte local: {LAYER_NAME}"),
                        html.Span("•"),
                        html.Span("Python + Dash + Leaflet + Plotly + GeoPandas"),
                    ],
                ),
            ],
        ),
    ],
)


# =============================================================================
# CALLBACK DOS FILTROS EM CASCATA
# =============================================================================


@callback(
    Output("filter-uf", "options"),
    Output("filter-uf", "value"),
    Output("filter-mun", "options"),
    Output("filter-mun", "value"),
    Output("filter-id-exp", "options"),
    Output("filter-id-exp", "value"),
    Input("filter-reg", "value"),
    Input("filter-uf", "value"),
    Input("filter-mun", "value"),
    State("filter-id-exp", "value"),
)
def update_cascade_options(
    reg: str | None,
    current_uf: str | None,
    current_mun: str | None,
    current_area_id: str | None,
):
    df_reg = DATA if not reg else DATA[DATA[FIELDS.reg] == reg]
    uf_options = unique_options(df_reg[FIELDS.uf])
    valid_ufs = {item["value"] for item in uf_options}
    uf_value = current_uf if current_uf in valid_ufs else None

    df_mun = df_reg if not uf_value else df_reg[df_reg[FIELDS.uf] == uf_value]
    mun_options = unique_options(df_mun[FIELDS.mun])
    valid_muns = {item["value"] for item in mun_options}
    mun_value = current_mun if current_mun in valid_muns else None

    df_id = df_mun if not mun_value else df_mun[df_mun[FIELDS.mun] == mun_value]
    id_options = unique_options(df_id[FIELDS.id])
    valid_ids = {item["value"] for item in id_options}
    id_value = current_area_id if current_area_id in valid_ids else None

    return uf_options, uf_value, mun_options, mun_value, id_options, id_value


# =============================================================================
# AÇÕES DAS TABELAS E EXPORTAÇÃO
# =============================================================================


def selected_ids_from_grid_value(value: Any) -> list[str]:
    """Normaliza selectedRows do AG Grid (linhas completas ou lista de IDs)."""
    if not value:
        return []

    if isinstance(value, dict):
        ids = value.get("ids")
        if isinstance(ids, list):
            return [str(item) for item in ids if item is not None]
        return []

    if isinstance(value, list):
        result: list[str] = []
        for row in value:
            if isinstance(row, dict) and row.get(INTERNAL_ID) is not None:
                result.append(str(row[INTERNAL_ID]))
        return result

    return []


def rows_to_selection_ids(rows: list[dict[str, Any]] | None) -> dict[str, list[str]]:
    ids = [
        str(row[INTERNAL_ID])
        for row in (rows or [])
        if row and row.get(INTERNAL_ID) is not None
    ]
    return {"ids": ids}


def export_fields_for_tab(tab: str | None) -> list[str]:
    fields = RISK_TABLE_FIELDS if tab == "tab-risk" else CLASS_TABLE_FIELDS
    return [field for field in fields if field != INTERNAL_ID and field in DATA.columns]


def selected_export_gdf(selected_ids: list[str], fields: list[str]) -> gpd.GeoDataFrame:
    selected_set = {str(item) for item in selected_ids}
    export_gdf = DATA[DATA[INTERNAL_ID].astype(str).isin(selected_set)].copy()

    order = {item: index for index, item in enumerate(selected_ids)}
    export_gdf["__export_order__"] = (
        export_gdf[INTERNAL_ID].astype(str).map(order).fillna(len(order))
    )
    export_gdf = export_gdf.sort_values("__export_order__")

    columns = [field for field in fields if field in export_gdf.columns] + ["geometry"]
    export_gdf = export_gdf[columns].copy()

    for column in fields:
        if column not in export_gdf.columns:
            continue
        series = export_gdf[column]
        if pd.api.types.is_datetime64_any_dtype(series):
            export_gdf[column] = series.dt.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(series.dtype, pd.StringDtype):
            export_gdf[column] = series.astype(object).where(series.notna(), None)

    return gpd.GeoDataFrame(export_gdf, geometry="geometry", crs=DATA.crs)


def csv_bytes(export_gdf: gpd.GeoDataFrame, fields: list[str]) -> bytes:
    table_df = pd.DataFrame(
        export_gdf[[field for field in fields if field in export_gdf.columns]]
    )
    text = table_df.to_csv(index=False, sep=";", lineterminator="\n")
    return text.encode("utf-8-sig")


def shapefile_zip_bytes(
    export_gdf: gpd.GeoDataFrame,
    archive_prefix: str = "shapefile",
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="painel_territorial_") as temp_dir:
        temp_path = Path(temp_dir)
        shp_path = temp_path / "areas_selecionadas.shp"

        export_gdf.to_file(
            shp_path,
            driver="ESRI Shapefile",
            encoding="UTF-8",
            index=False,
        )

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path in sorted(temp_path.glob("areas_selecionadas.*")):
                archive.write(file_path, arcname=f"{archive_prefix}/{file_path.name}")
        return buffer.getvalue()


def combined_export_zip_bytes(
    export_gdf: gpd.GeoDataFrame,
    fields: list[str],
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="painel_territorial_") as temp_dir:
        temp_path = Path(temp_dir)
        shp_path = temp_path / "areas_selecionadas.shp"
        csv_path = temp_path / "tabela_selecionada.csv"

        csv_path.write_bytes(csv_bytes(export_gdf, fields))
        export_gdf.to_file(
            shp_path,
            driver="ESRI Shapefile",
            encoding="UTF-8",
            index=False,
        )

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(csv_path, arcname=csv_path.name)
            for file_path in sorted(temp_path.glob("areas_selecionadas.*")):
                archive.write(file_path, arcname=f"shapefile/{file_path.name}")
        return buffer.getvalue()


@callback(
    Output("grid-class", "selectedRows"),
    Output("grid-risk", "selectedRows"),
    Input("table-select-all", "n_clicks"),
    Input("table-clear-selection", "n_clicks"),
    Input("child-reset-token", "data"),
    State("table-tabs", "value"),
    State("grid-class", "virtualRowData"),
    State("grid-risk", "virtualRowData"),
    State("grid-class", "rowData"),
    State("grid-risk", "rowData"),
    prevent_initial_call=True,
)
def table_selection_actions(
    _select_all_clicks: int | None,
    _clear_selection_clicks: int | None,
    _child_reset_token: int | None,
    active_tab: str | None,
    class_virtual_rows: list[dict[str, Any]] | None,
    risk_virtual_rows: list[dict[str, Any]] | None,
    class_rows: list[dict[str, Any]] | None,
    risk_rows: list[dict[str, Any]] | None,
):
    # Selecionar/desselecionar uma área no mapa funciona como um reset dos
    # filtros-filho. A seleção da tabela precisa ser zerada junto.
    if ctx.triggered_id in {"table-clear-selection", "child-reset-token"}:
        return [], []

    if ctx.triggered_id != "table-select-all":
        return no_update, no_update

    if active_tab == "tab-risk":
        visible_rows = risk_virtual_rows if risk_virtual_rows is not None else risk_rows
        return no_update, rows_to_selection_ids(visible_rows)

    visible_rows = class_virtual_rows if class_virtual_rows is not None else class_rows
    return rows_to_selection_ids(visible_rows), no_update


@callback(
    Output("grid-class", "filterModel"),
    Output("grid-risk", "filterModel"),
    Input("table-clear-filters", "n_clicks"),
    Input("child-reset-token", "data"),
    prevent_initial_call=True,
)
def clear_table_filters(
    _clicks: int | None,
    _child_reset_token: int | None,
):
    # O clique vazio no mapa deve limpar os filtros digitados nas colunas.
    # O mesmo reset também é executado ao iniciar uma nova seleção espacial,
    # garantindo que a tabela represente exatamente o polígono escolhido.
    return {}, {}


@callback(
    Output("table-export-selected", "disabled"),
    Input("table-tabs", "value"),
    Input("grid-class", "selectedRows"),
    Input("grid-risk", "selectedRows"),
)
def toggle_export_button(
    active_tab: str | None,
    class_selected: Any,
    risk_selected: Any,
):
    selected_value = risk_selected if active_tab == "tab-risk" else class_selected
    return not bool(selected_ids_from_grid_value(selected_value))


@callback(
    Output("export-menu", "className"),
    Input("table-export-selected", "n_clicks"),
    Input("table-export-confirm", "n_clicks"),
    Input("table-tabs", "value"),
    Input("grid-class", "selectedRows"),
    Input("grid-risk", "selectedRows"),
    State("export-menu", "className"),
    prevent_initial_call=True,
)
def toggle_export_menu(
    _open_clicks: int | None,
    _confirm_clicks: int | None,
    active_tab: str | None,
    class_selected: Any,
    risk_selected: Any,
    current_class: str | None,
):
    selected_value = risk_selected if active_tab == "tab-risk" else class_selected
    if not selected_ids_from_grid_value(selected_value):
        return "export-menu export-menu-hidden"

    if ctx.triggered_id in {"table-export-confirm", "table-tabs"}:
        return "export-menu export-menu-hidden"

    if ctx.triggered_id in {"grid-class", "grid-risk"}:
        return no_update

    is_open = current_class and "export-menu-open" in current_class
    return (
        "export-menu export-menu-hidden"
        if is_open
        else "export-menu export-menu-open"
    )


@callback(
    Output("table-export-confirm", "disabled"),
    Input("export-options", "value"),
)
def toggle_export_confirm(export_options: list[str] | None):
    return not bool(export_options)


@callback(
    Output("table-download", "data"),
    Input("table-export-confirm", "n_clicks"),
    State("table-tabs", "value"),
    State("grid-class", "selectedRows"),
    State("grid-risk", "selectedRows"),
    State("export-options", "value"),
    prevent_initial_call=True,
)
def export_selected_rows(
    _clicks: int | None,
    active_tab: str | None,
    class_selected: Any,
    risk_selected: Any,
    export_options: list[str] | None,
):
    selected_value = risk_selected if active_tab == "tab-risk" else class_selected
    selected_ids = selected_ids_from_grid_value(selected_value)
    formats = set(export_options or [])

    if not selected_ids or not formats:
        return no_update

    fields = export_fields_for_tab(active_tab)
    export_gdf = selected_export_gdf(selected_ids, fields)
    if export_gdf.empty:
        return no_update

    if formats == {"table"}:
        return dcc.send_bytes(
            csv_bytes(export_gdf, fields),
            "areas_selecionadas.csv",
            type="text/csv;charset=utf-8",
        )

    if formats == {"geometry"}:
        return dcc.send_bytes(
            shapefile_zip_bytes(export_gdf),
            "areas_selecionadas_shapefile.zip",
            type="application/zip",
        )

    return dcc.send_bytes(
        combined_export_zip_bytes(export_gdf, fields),
        "areas_selecionadas.zip",
        type="application/zip",
    )


# =============================================================================
# CALLBACK DAS INTERAÇÕES
# =============================================================================


def feature_id_from_click(click_data: dict[str, Any] | None) -> str | None:
    if not click_data:
        return None
    properties = click_data.get("properties") or {}
    feature = click_data.get("feature") or {}
    value = properties.get(INTERNAL_ID)
    if value is None:
        value = click_data.get("id")
    if value is None:
        value = feature.get("id")
    if value is None:
        value = (feature.get("properties") or {}).get(INTERNAL_ID)
    return None if value is None else str(value)


def normalize_map_center(center: Any) -> list[float] | None:
    """Normaliza o centro rastreado pelo dash-leaflet para [lat, lon]."""
    if center is None:
        return None

    if isinstance(center, dict):
        lat = center.get("lat")
        lon = center.get("lng", center.get("lon"))
        if lat is not None and lon is not None:
            return [float(lat), float(lon)]

    if isinstance(center, (list, tuple)) and len(center) >= 2:
        return [float(center[0]), float(center[1])]

    return None


def empty_interaction_state() -> dict[str, Any]:
    return {"selected_class": None, "selected_ids": []}


def empty_map_selection_state() -> dict[str, Any]:
    return {
        "selected_id": None,
        "return_center": None,
        "return_zoom": None,
        "restore_view": False,
    }


@callback(
    Output("interaction-state", "data"),
    Output("map-selection-state", "data"),
    Output("child-reset-token", "data"),
    Input("class-chart", "clickData"),
    Input("grid-class", "selectedRows"),
    Input("grid-risk", "selectedRows"),
    Input("area-polygons", "n_clicks"),
    Input("area-clusters", "n_clicks"),
    Input("geo-map", "n_clicks"),
    Input("filter-reg", "value"),
    Input("filter-uf", "value"),
    Input("filter-mun", "value"),
    Input("filter-id-exp", "value"),
    State("area-polygons", "clickData"),
    State("area-clusters", "clickData"),
    State("interaction-state", "data"),
    State("map-selection-state", "data"),
    State("child-reset-token", "data"),
    State("geo-map", "center"),
    State("geo-map", "zoom"),
    prevent_initial_call=True,
)
def update_interaction_state(
    chart_click: dict[str, Any] | None,
    selected_class_rows: list[dict[str, Any]] | None,
    selected_risk_rows: list[dict[str, Any]] | None,
    _polygon_n_clicks: int | None,
    _cluster_n_clicks: int | None,
    _map_n_clicks: int | None,
    _reg: str | None,
    _uf: str | None,
    _mun: str | None,
    _area_id: str | None,
    polygon_click: dict[str, Any] | None,
    cluster_click: dict[str, Any] | None,
    interaction_state: dict[str, Any] | None,
    map_state: dict[str, Any] | None,
    reset_token: int | None,
    map_center: Any,
    map_zoom: float | int | None,
):
    """Controla filtros-filho sem contaminar os filtros globais.

    Hierarquia:
        filtros globais -> seleção/interações do painel.

    A seleção espacial possui estado próprio. Isso é importante porque o AG Grid
    pode emitir ``selectedRows=[]`` automaticamente quando seu ``rowData`` muda;
    esse evento nunca deve apagar uma seleção ativa do mapa.
    """
    current = dict(interaction_state or empty_interaction_state())
    current_map = dict(map_state or empty_map_selection_state())
    token = int(reset_token or 0)
    triggered_id = ctx.triggered_id
    triggered_props = set(ctx.triggered_prop_ids)
    polygon_clicked = "area-polygons.n_clicks" in triggered_props
    cluster_clicked = "area-clusters.n_clicks" in triggered_props
    map_clicked = "geo-map.n_clicks" in triggered_props

    # Os filtros globais são pais. Quando qualquer um deles muda, os filtros-filho
    # são zerados, mas os próprios valores globais permanecem sob controle dos
    # dropdowns e nunca são alterados por este callback.
    if triggered_id in {"filter-reg", "filter-uf", "filter-mun", "filter-id-exp"}:
        return empty_interaction_state(), empty_map_selection_state(), token + 1

    # Clique em polígono: inicia uma seleção espacial exclusiva. Guardamos a
    # câmera ANTES do zoom da seleção para restaurá-la no clique vazio.
    if polygon_clicked:
        feature_id = feature_id_from_click(polygon_click)
        if not feature_id:
            return no_update, no_update, no_update

        new_map_state = {
            "selected_id": feature_id,
            "return_center": normalize_map_center(map_center),
            "return_zoom": float(map_zoom) if map_zoom is not None else None,
            "restore_view": False,
        }
        return empty_interaction_state(), new_map_state, token + 1

    # Ponto individual do layer clusterizado também pode selecionar a área.
    # O círculo agregado do cluster continua 100% nativo do Leaflet e apenas dá zoom.
    if cluster_clicked:
        properties = (cluster_click or {}).get("properties") or {}
        if properties.get("cluster"):
            return no_update, no_update, no_update

        feature_id = feature_id_from_click(cluster_click)
        if not feature_id:
            return no_update, no_update, no_update

        new_map_state = {
            "selected_id": feature_id,
            "return_center": normalize_map_center(map_center),
            "return_zoom": float(map_zoom) if map_zoom is not None else None,
            "restore_view": False,
        }
        return empty_interaction_state(), new_map_state, token + 1

    # Clique no fundo só tem função quando existe uma seleção espacial ativa.
    # Nesse caso ele funciona como um "Limpar painel parcial": limpa TODOS os
    # filtros-filho, mas preserva Regional/UF/Município/ID_EXP e solicita que a
    # câmera volte exatamente para onde estava antes da seleção.
    if map_clicked and not polygon_clicked and not cluster_clicked:
        if not current_map.get("selected_id"):
            return no_update, no_update, no_update

        cleared_map_state = {
            "selected_id": None,
            "return_center": current_map.get("return_center"),
            "return_zoom": current_map.get("return_zoom"),
            "restore_view": True,
        }
        return empty_interaction_state(), cleared_map_state, token + 1

    # Enquanto o mapa está filtrado para uma única área, eventos automáticos da
    # tabela e cliques no gráfico não podem substituir a seleção espacial.
    if current_map.get("selected_id"):
        return no_update, no_update, no_update

    if triggered_id == "class-chart" and chart_click:
        points = chart_click.get("points", [])
        if points:
            label = points[0].get("label")
            current["selected_class"] = (
                None if current.get("selected_class") == label else label
            )
            current["selected_ids"] = []
            return current, no_update, no_update
        return no_update, no_update, no_update

    if triggered_id == "grid-class":
        ids = selected_ids_from_grid_value(selected_class_rows)
        if ids == list(current.get("selected_ids") or []):
            return no_update, no_update, no_update
        current["selected_ids"] = ids
        return current, no_update, no_update

    if triggered_id == "grid-risk":
        ids = selected_ids_from_grid_value(selected_risk_rows)
        if ids == list(current.get("selected_ids") or []):
            return no_update, no_update, no_update
        current["selected_ids"] = ids
        return current, no_update, no_update

    return no_update, no_update, no_update


@callback(
    Output("app-url", "href"),
    Input("reset-dashboard", "n_clicks"),
    prevent_initial_call=True,
)
def reset_dashboard(_: int):
    return "/"


# =============================================================================
# CALLBACK PRINCIPAL
# =============================================================================


STAGE_LABELS = [label for label, _ in STAGE_FIELDS] + ["CONCLUIDO"]

# Saidas do painel. As camadas-base e o viewport ficam em callbacks separados,
# para que uma selecao nunca recrie os GeoJSON originais.
PANEL_OUTPUTS: list[Output] = [
    Output("metric-unidades", "children"),
    Output("metric-areas", "children"),
]

for stage_label in STAGE_LABELS:
    key = stage_label.lower().replace("í", "i")
    PANEL_OUTPUTS.extend(
        [
            Output(f"stage-{key}-areas", "children"),
            Output(f"stage-{key}-unidades", "children"),
        ]
    )

PANEL_OUTPUTS.extend(
    [
        Output("class-chart", "figure"),
        Output("grid-class", "rowData"),
        Output("grid-risk", "rowData"),
        Output("filter-context", "children"),
        Output("story-content", "children"),
    ]
)


# -----------------------------------------------------------------------------
# 1) CAMADAS-BASE
# -----------------------------------------------------------------------------
# Este callback depende SOMENTE dos filtros-pai. Selecionar poligono, linha,
# classe ou limpar a selecao nao executa este bloco e nao recria clusters/poligonos.
@callback(
    Output("area-polygons", "data"),
    Output("area-clusters", "data"),
    Input("filter-reg", "value"),
    Input("filter-uf", "value"),
    Input("filter-mun", "value"),
    Input("filter-id-exp", "value"),
)
def update_base_map_layers(
    reg: str | None,
    uf: str | None,
    mun: str | None,
    area_id: str | None,
):
    base_df = filter_base_data(reg, uf, mun, area_id)
    return polygon_geojson(base_df), point_geojson(base_df)


@callback(
    Output("area-clusters", "data", allow_duplicate=True),
    Input("interaction-state", "data"),
    State("filter-reg", "value"),
    State("filter-uf", "value"),
    State("filter-mun", "value"),
    State("filter-id-exp", "value"),
    prevent_initial_call=True,
)
def filter_cluster_points_by_chart(
    interaction: dict[str, Any] | None,
    reg: str | None,
    uf: str | None,
    mun: str | None,
    area_id: str | None,
):
    state = interaction or empty_interaction_state()
    selected_class = state.get("selected_class")
    cluster_df = filter_base_data(reg, uf, mun, area_id)

    if selected_class:
        cluster_df = cluster_df[cluster_df[FIELDS.classe] == selected_class]

    return point_geojson(cluster_df)


# -----------------------------------------------------------------------------
# 2) OVERLAY SELECIONADO, VISIBILIDADE DAS CAMADAS E CAMERA
# -----------------------------------------------------------------------------
@callback(
    Output("selected-polygons", "data"),
    Output("area-polygons", "hideout"),
    Output("polygon-pane", "style"),
    Output("cluster-pane", "style"),
    Output("geo-map", "viewport"),
    Input("filter-reg", "value"),
    Input("filter-uf", "value"),
    Input("filter-mun", "value"),
    Input("filter-id-exp", "value"),
    Input("interaction-state", "data"),
    Input("map-selection-state", "data"),
    Input("map-home", "n_clicks"),
)
def update_map_selection_and_view(
    reg: str | None,
    uf: str | None,
    mun: str | None,
    area_id: str | None,
    interaction: dict[str, Any] | None,
    map_selection: dict[str, Any] | None,
    _home_clicks: int | None,
):
    state = interaction or empty_interaction_state()
    map_state = map_selection or empty_map_selection_state()
    selected_class = state.get("selected_class")
    base_df = filter_base_data(reg, uf, mun, area_id)
    valid_ids = set(base_df[INTERNAL_ID].astype(str))

    map_selected_id = map_state.get("selected_id")
    map_selected_id = None if map_selected_id is None else str(map_selected_id)
    if map_selected_id not in valid_ids:
        map_selected_id = None

    selected_ids = [
        str(item) for item in (state.get("selected_ids") or [])
        if str(item) in valid_ids
    ]

    triggered_props = set(ctx.triggered_prop_ids)
    global_filter_triggered = bool(
        triggered_props
        & {
            "filter-reg.value",
            "filter-uf.value",
            "filter-mun.value",
            "filter-id-exp.value",
        }
    )
    map_state_triggered = "map-selection-state.data" in triggered_props
    interaction_triggered = "interaction-state.data" in triggered_props
    home_requested = "map-home.n_clicks" in triggered_props

    # A camada original nunca e removida nem recriada durante a selecao.
    # O hideout deixa somente o poligono clicado visivel.
    selected_data = {"type": "FeatureCollection", "features": []}
    polygon_hideout = {
        "selectedId": map_selected_id,
        "selectedClass": selected_class,
    }
    polygon_style = {"zIndex": 420, "display": "block"}
    cluster_style = (
        {"zIndex": 520, "display": "none"}
        if map_selected_id
        else {"zIndex": 520, "display": "block"}
    )

    if home_requested:
        viewport = viewport_for_bounds(NATIONAL_BOUNDS)
    elif map_state_triggered and map_selected_id:
        selected_df = base_df[
            base_df[INTERNAL_ID].astype(str) == map_selected_id
        ]
        viewport = viewport_for_bounds(bounds_for_df(selected_df))
    elif map_state_triggered and map_state.get("restore_view"):
        return_center = map_state.get("return_center")
        return_zoom = map_state.get("return_zoom")
        if return_center is not None and return_zoom is not None:
            viewport = {
                "center": return_center,
                "zoom": float(return_zoom),
                "transition": "setView",
                "options": {"animate": True, "duration": 0.35},
            }
        else:
            viewport = no_update
    elif global_filter_triggered:
        viewport = viewport_for_bounds(
            bounds_for_df(base_df) if not base_df.empty
            else NATIONAL_BOUNDS
        )
    elif interaction_triggered and selected_ids:
        target_df = base_df[
            base_df[INTERNAL_ID].astype(str).isin(set(selected_ids))
        ]
        viewport = viewport_for_bounds(bounds_for_df(target_df))
    else:
        viewport = no_update

    return selected_data, polygon_hideout, polygon_style, cluster_style, viewport


# -----------------------------------------------------------------------------
# 3) INDICADORES, GRAFICO, STORYTELLING E TABELAS
# -----------------------------------------------------------------------------
@callback(
    *PANEL_OUTPUTS,
    Input("filter-reg", "value"),
    Input("filter-uf", "value"),
    Input("filter-mun", "value"),
    Input("filter-id-exp", "value"),
    Input("interaction-state", "data"),
    Input("map-selection-state", "data"),
)
def update_dashboard_panel(
    reg: str | None,
    uf: str | None,
    mun: str | None,
    area_id: str | None,
    interaction: dict[str, Any] | None,
    map_selection: dict[str, Any] | None,
):
    state = interaction or empty_interaction_state()
    map_state = map_selection or empty_map_selection_state()

    selected_class = state.get("selected_class")
    table_selected_ids = [str(item) for item in (state.get("selected_ids") or [])]
    map_selected_id = map_state.get("selected_id")
    map_selected_id = None if map_selected_id is None else str(map_selected_id)

    base_df = filter_base_data(reg, uf, mun, area_id)
    valid_ids = set(base_df[INTERNAL_ID].astype(str))
    table_selected_ids = [item for item in table_selected_ids if item in valid_ids]
    if map_selected_id not in valid_ids:
        map_selected_id = None

    if map_selected_id:
        selected_class_effective = None
        selected_ids = [map_selected_id]
    else:
        selected_class_effective = selected_class
        selected_ids = table_selected_ids

    story_selected_ids = list(selected_ids)
    if area_id and not story_selected_ids:
        story_selected_ids = base_df[INTERNAL_ID].astype(str).tolist()

    chart_df = base_df
    if selected_ids:
        chart_df = chart_df[
            chart_df[INTERNAL_ID].astype(str).isin(set(selected_ids))
        ]

    target_df = apply_interactions(
        base_df,
        selected_class_effective,
        selected_ids,
    )

    table_df = base_df
    if selected_class_effective:
        table_df = table_df[table_df[FIELDS.classe] == selected_class_effective]
    if map_selected_id:
        table_df = table_df[
            table_df[INTERNAL_ID].astype(str) == map_selected_id
        ]

    total_unidades = target_df[FIELDS.unidades].sum(min_count=1)
    area_total = len(target_df)

    stage_values: list[str] = []
    for stage_label in STAGE_LABELS:
        stage_subset = target_df[target_df[INTERNAL_STAGE] == stage_label]
        stage_values.extend(
            [
                format_integer(len(stage_subset)),
                format_integer(stage_subset[FIELDS.unidades].sum(min_count=1)),
            ]
        )

    context_parts = [value for value in [reg, uf, mun] if value]
    if area_id:
        context_parts.append(f"ID_EXP {area_id}")
    if selected_class_effective:
        context_parts.append(f"Classe {selected_class_effective}")
    if map_selected_id:
        context_parts.append("1 área selecionada no mapa")
    elif selected_ids:
        context_parts.append(f"{len(selected_ids)} área(s) selecionada(s)")
    context_text = " • ".join(context_parts) if context_parts else "Visão nacional"

    return (
        format_integer(total_unidades),
        format_integer(area_total),
        *stage_values,
        make_class_chart(chart_df, selected_class_effective),
        dataframe_records(table_df, CLASS_TABLE_FIELDS),
        dataframe_records(table_df, RISK_TABLE_FIELDS),
        context_text,
        build_story(base_df, story_selected_ids),
    )


# =============================================================================
# EXECUÇÃO
# =============================================================================


def open_browser() -> None:
    time.sleep(1.5)
    webbrowser.open_new(f"http://{HOST}:{PORT}")


if __name__ == "__main__":
    print_banner("Painel territorial — SERVIDOR LOCAL")
    print(f" Acesse: http://{HOST}:{PORT}")
    print(" Para encerrar, pressione CTRL+C no terminal.")

    if OPEN_BROWSER_AUTOMATICALLY and not DEBUG:
        threading.Thread(target=open_browser, daemon=True).start()

    app.run(host=HOST, port=PORT, debug=DEBUG)
