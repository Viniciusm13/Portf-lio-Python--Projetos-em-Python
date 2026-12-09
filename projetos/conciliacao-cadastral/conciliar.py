import argparse
import os
from pathlib import Path
import geopandas as gpd
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("geometria", type=Path)
parser.add_argument("planilha", type=Path)
parser.add_argument("saida", type=Path)
parser.add_argument("--aba", default="dados")
parser.add_argument("--chave-geometria", default="codigo")
parser.add_argument("--chave-planilha", default="codigo")
args = parser.parse_args()
SHP_PATH, XLSX_PATH, OUT_DIR = args.geometria, args.planilha, args.saida
SHEET_NAME, SHP_FIELD, EXCEL_COL = args.aba, args.chave_geometria, args.chave_planilha
OUT_DIR.mkdir(parents=True, exist_ok=True)

def normalize_key(x):
    """
    - Converte para string
    - Remove espaços
    - Remove .0 comum quando Excel lê números como float (ex: 123.0)
    - Mantém zeros à esquerda se já vierem como texto
    """
    if pd.isna(x):
        return None
    s = str(x).strip()

    if s == "" or s.lower() in ("none", "nan"):
        return None

    # Se vier no formato "123.0" (muito comum do Excel), vira "123"
    if s.endswith(".0"):
        head = s[:-2]
        if head.isdigit():
            s = head

    return s


# ============================================================
# 3) Ler SHP e extrair chaves
# ============================================================
gdf = gpd.read_file(SHP_PATH)

if SHP_FIELD not in gdf.columns:
    raise ValueError(f"Campo '{SHP_FIELD}' não existe no SHP. Campos disponíveis: {list(gdf.columns)}")

shp_keys_raw = gdf[SHP_FIELD].tolist()
shp_keys = [normalize_key(v) for v in shp_keys_raw]
shp_keys = [v for v in shp_keys if v is not None]

# ============================================================
# 4) Ler Excel (aba Pátios) e extrair chaves
# ============================================================
# dtype=str ajuda a preservar zeros à esquerda quando a coluna já é texto.
# Se o Excel tiver a coluna como número, ainda pode vir como "123" ou "123.0",
# e a normalize_key resolve.
df_x = pd.read_excel(XLSX_PATH, sheet_name=SHEET_NAME, dtype={EXCEL_COL: "string"}, engine="openpyxl")

if EXCEL_COL not in df_x.columns:
    raise ValueError(f"Coluna '{EXCEL_COL}' não existe na aba '{SHEET_NAME}'. Colunas: {list(df_x.columns)}")

excel_keys_raw = df_x[EXCEL_COL].tolist()
excel_keys = [normalize_key(v) for v in excel_keys_raw]
excel_keys = [v for v in excel_keys if v is not None]

# ============================================================
# 5) Comparar conjuntos (valores únicos)
# ============================================================
set_shp = set(shp_keys)
set_excel = set(excel_keys)

match = sorted(set_shp.intersection(set_excel))
apenas_shp = sorted(set_shp.difference(set_excel))
apenas_excel = sorted(set_excel.difference(set_shp))
nao_match = sorted(set_shp.symmetric_difference(set_excel))  # só em um dos dois

# ============================================================
# 6) Exportar 4 arquivos Excel
# ============================================================
def export_xlsx(values, out_name, extra_cols=None):
    data = {"codigo": values}
    if extra_cols:
        data.update(extra_cols)
    pd.DataFrame(data).to_excel(os.path.join(OUT_DIR, out_name), index=False, engine="openpyxl")

export_xlsx(match, "01_MATCH.xlsx")

# Para "não match", é útil dizer a origem
origem = []
for v in nao_match:
    if v in set_shp and v not in set_excel:
        origem.append("APENAS_SHP")
    elif v in set_excel and v not in set_shp:
        origem.append("APENAS_EXCEL")
    else:
        origem.append("")

export_xlsx(nao_match, "02_NAO_MATCH.xlsx", extra_cols={"origem": origem})
export_xlsx(apenas_shp, "03_APENAS_SHP.xlsx")
export_xlsx(apenas_excel, "04_APENAS_EXCEL.xlsx")

# ============================================================
# 7) Resumo no console
# ============================================================
print("===================================================")
print("RESULTADO DA COMPARAÇÃO")
print("===================================================")
print(f"SHP  (únicos): {len(set_shp)}")
print(f"Excel(únicos): {len(set_excel)}")
print("---------------------------------------------------")
print(f"MATCH (nos dois): {len(match)}")
print(f"APENAS SHP      : {len(apenas_shp)}")
print(f"APENAS EXCEL    : {len(apenas_excel)}")
print(f"NÃO MATCH total : {len(nao_match)}")
print("---------------------------------------------------")
print("Arquivos gerados em:")
print(OUT_DIR)
print("===================================================")
