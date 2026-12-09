from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

# =============================================================================
# CONFIG - ALTERE AQUI
# =============================================================================
PASTA_RAIZ = None
SAIDA_XLSX = None

# Se True, conta "" e "   " como nulo para campos texto
CONTAR_STRING_VAZIA_COMO_NULO = True

# Se True, cria também a linha do "Shape" (geometria) usando a coluna geometry
INCLUIR_SHAPE = True

# Se False, não lê geometria (mais rápido). Se INCLUIR_SHAPE=True, isso será ignorado e a geometria será lida.
LER_GEOMETRIA = False
# =============================================================================


def achar_gdbs(pasta_raiz: str) -> list[Path]:
    raiz = Path(pasta_raiz)
    if not raiz.exists():
        raise FileNotFoundError(f"Pasta raiz não existe: {pasta_raiz}")
    # Só entra em diretórios que terminam com .gdb (pasta backup normal será ignorada)
    return sorted([p for p in raiz.rglob("*.gdb") if p.is_dir()])


def listar_camadas(gdb_path: Path) -> list[str]:
    try:
        import fiona
    except ImportError:
        from pyogrio import list_layers
        return [nome for nome, _ in list_layers(gdb_path)]
    return list(fiona.listlayers(str(gdb_path)))


def ler_layer_pyogrio(gdb_path: Path, layer: str, ler_geom: bool) -> pd.DataFrame:
    from pyogrio import read_dataframe
    return read_dataframe(
        str(gdb_path),
        layer=layer,
        read_geometry=ler_geom,
    )


def ler_layer_geopandas(gdb_path: Path, layer: str, ler_geom: bool) -> pd.DataFrame:
    import geopandas as gpd
    gdf = gpd.read_file(str(gdb_path), layer=layer)
    if not ler_geom and "geometry" in gdf.columns:
        # derruba a geometria se não quiser ler (economiza memória)
        return pd.DataFrame(gdf.drop(columns=["geometry"]))
    return gdf


def contar_nulos_serie(s: pd.Series) -> int:
    nulos = s.isna()

    if CONTAR_STRING_VAZIA_COMO_NULO and s.dtype == "object":
        # conta "" e "   " como nulo
        # (astype("string") evita erro com None misturado)
        nulos = nulos | s.astype("string").str.strip().eq("")

    return int(nulos.sum())


def main():
    # tenta pyogrio (rápido). se não tiver, vai de geopandas
    try:
        import pyogrio  # noqa: F401
        tem_pyogrio = True
        print("[INFO] Backend leitura: pyogrio (principal) + geopandas (fallback)")
    except Exception:
        tem_pyogrio = False
        print("[INFO] Backend leitura: geopandas (pyogrio não disponível)")

    registros: list[dict] = []
    erros: list[dict] = []

    gdbs = achar_gdbs(PASTA_RAIZ)
    print(f"[INFO] GDBs encontrados: {len(gdbs)}")

    for gdb_path in gdbs:
        print(f"\n[INFO] GDB: {gdb_path}")

        # lista layers com fiona (estável)
        try:
            layer_names = listar_camadas(gdb_path)
        except Exception as e:
            erros.append({"GDB": gdb_path.name, "LAYER": None, "ERRO": f"Falha listando layers (fiona): {e}"})
            print(f"[ERRO] Não consegui listar layers: {e}")
            continue

        print(f"[INFO] Layers: {len(layer_names)}")

        for layer in layer_names:
            print(f"  - [INFO] Lendo layer: {layer}")

            try:
                # Se quiser contar "Shape", precisa ler geometria
                ler_geom = True if INCLUIR_SHAPE else LER_GEOMETRIA

                # lê com pyogrio se possível; se falhar, cai pro geopandas
                if tem_pyogrio:
                    try:
                        df = ler_layer_pyogrio(gdb_path, layer, ler_geom)
                    except Exception as e_py:
                        print(f"    [WARN] pyogrio falhou ({e_py}); tentando geopandas...")
                        df = ler_layer_geopandas(gdb_path, layer, ler_geom)
                else:
                    df = ler_layer_geopandas(gdb_path, layer, ler_geom)

                total = int(len(df))

                # Monta lista de campos
                colunas = list(df.columns)

                # "Shape" (geometria) no modelo
                if INCLUIR_SHAPE and "geometry" in colunas:
                    nulos_shape = int(df["geometry"].isna().sum())
                    registros.append({
                        "GRUPO": "",
                        "NOME_ARQUIVO": layer,
                        "NOME_CAMPO": "Shape",
                        "TOTAL_REGISTRO_CAMPO": total,
                        "NULOS_CAMPO": nulos_shape,
                        "NAO_NULOS_CAMPO": total - nulos_shape,
                    })

                # Campos “normais” (exclui geometry se existir, porque já virou "Shape")
                for col in colunas:
                    if col == "geometry":
                        continue

                    n_nulos = contar_nulos_serie(df[col])

                    registros.append({
                        "GRUPO": "",
                        "NOME_ARQUIVO": layer,
                        "NOME_CAMPO": str(col),
                        "TOTAL_REGISTRO_CAMPO": total,
                        "NULOS_CAMPO": n_nulos,
                        "NAO_NULOS_CAMPO": total - n_nulos,
                    })

            except Exception as e:
                erros.append({"GDB": gdb_path.name, "LAYER": layer, "ERRO": str(e)})
                print(f"    [ERRO] Falhou: {e}")
                continue

    # DataFrame final
    df_out = pd.DataFrame(registros, columns=[
        "GRUPO", "NOME_ARQUIVO", "NOME_CAMPO",
        "TOTAL_REGISTRO_CAMPO", "NULOS_CAMPO", "NAO_NULOS_CAMPO"
    ])

    # garantir int
    for c in ["TOTAL_REGISTRO_CAMPO", "NULOS_CAMPO", "NAO_NULOS_CAMPO"]:
        if c in df_out.columns and len(df_out) > 0:
            df_out[c] = pd.to_numeric(df_out[c], errors="coerce").fillna(0).astype("int64")

    df_erros = pd.DataFrame(erros, columns=["GDB", "LAYER", "ERRO"])

    # salvar Excel
    out_path = Path(SAIDA_XLSX)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df_out.to_excel(writer, sheet_name="AUDITORIA", index=False)
        if len(df_erros) > 0:
            df_erros.to_excel(writer, sheet_name="ERROS", index=False)

    print("\n[OK] Finalizado.")
    print(f"[OK] Linhas na auditoria: {len(df_out)}")
    print(f"[OK] Arquivo: {out_path}")
    if len(df_erros) > 0:
        print(f"[ATENCAO] Erros: {len(df_erros)} (veja a aba ERROS)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pasta", type=Path)
    parser.add_argument("relatorio", type=Path)
    args = parser.parse_args()
    PASTA_RAIZ = args.pasta
    SAIDA_XLSX = args.relatorio
    main()
