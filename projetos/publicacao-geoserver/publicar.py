import os
from pathlib import Path
import requests # requests.auth._basic_auth_str precisa de 'requests'
import tqdm

# ----------- CONFIGURE AQUI ------------------------------------
GS_URL = os.environ["GEOSERVER_URL"].rstrip("/")
GS_USER = os.environ["GEOSERVER_USER"]
GS_PASS = os.environ["GEOSERVER_PASSWORD"]
WORKSPACE = os.environ["GEOSERVER_WORKSPACE"]

SHAPE_DIR_STR = os.environ["GIS_SHAPES"]
STYLE_DIR_STR = os.environ["GIS_ESTILOS"]
# ---------------------------------------------------------------

SHAPE_DIR = Path(SHAPE_DIR_STR)
STYLE_DIR = Path(STYLE_DIR_STR)

# Bloco de teste de leitura SLD (opcional, pode ser comentado)
# print("\n--- INICIANDO TESTE DE LEITURA DO ARQUIVO SLD ---")
# ... (código do teste de leitura como antes) ...
# print("--- FIM DO TESTE DE LEITURA DO ARQUIVO SLD ---\n")

zip_paths = list(SHAPE_DIR.glob("*.zip"))
sld_map   = {p.stem: p for p in STYLE_DIR.glob("*.sld")}

print(f"Processamento principal iniciado: {len(zip_paths)} ZIP(s)  •  {len(sld_map)} SLD(s) encontrados")

# A session ainda será usada para upload_zip e para o POST inicial do estilo,
# e para definir o estilo padrão. Apenas o PUT do estilo será feito com requests.put direto.
session = requests.Session()
session.auth = (GS_USER, GS_PASS) # Configura autenticação para a session

# -----------------------------------------------------------------
def upload_zip(zippath: Path) -> None:
    name = zippath.stem
    print(f"\n⏫  (overwrite) {name}.zip")
    if os.getenv("GIS_SUBSTITUIR") != "1":
        exists = session.get(f"{GS_URL}/rest/workspaces/{WORKSPACE}/datastores/{name}.json", timeout=30)
        if exists.status_code == 200:
            raise RuntimeError(f"O datastore {name} já existe.")
        if exists.status_code != 404:
            exists.raise_for_status()
    if os.getenv("GIS_SUBSTITUIR") == "1":
        r_del_layer = session.delete(f"{GS_URL}/rest/layers/{WORKSPACE}:{name}")
        if r_del_layer.status_code not in (200, 404): print(f" ⚠️  Aviso ao deletar layer {name}: {r_del_layer.status_code} - {r_del_layer.text}")
        r_del_ds = session.delete(f"{GS_URL}/rest/workspaces/{WORKSPACE}/datastores/{name}", params={"recurse": "true"})
        if r_del_ds.status_code not in (200, 404): print(f" ⚠️  Aviso ao deletar datastore {name}: {r_del_ds.status_code} - {r_del_ds.text}")
    with open(zippath, "rb") as fh:
        r_put_zip = session.put(f"{GS_URL}/rest/workspaces/{WORKSPACE}/datastores/{name}/file.shp", data=fh, headers={"Content-Type": "application/zip"})
    if r_put_zip.status_code not in (201, 202): raise RuntimeError(f"Falha upload ZIP {name}: HTTP {r_put_zip.status_code} - {r_put_zip.text}")
    print(f"✅ ZIP {name} enviado com sucesso.")

# -----------------------------------------------------------------
def choose_base_ctype(sld_path: Path) -> str:
    try:
        with open(sld_path, "rb") as fh_check: chunk = fh_check.read(400).decode("utf-8", "ignore").lower()
    except Exception as e:
        print(f" ⚠  Aviso ao detectar versão SLD para {sld_path.name}: {e}. Usando SLD 1.0 como fallback.")
        return "application/vnd.ogc.sld+xml"
    return "application/vnd.ogc.se+xml" if 'version="1.1' in chunk or "<se:" in chunk else "application/vnd.ogc.sld+xml"

def upload_style(layer: str, sld_path: Path) -> None:
    print(f" 🎨  Processando estilo {sld_path.name} para a camada '{layer}'")
    base_ctype = choose_base_ctype(sld_path)
    ctype_with_charset = f"{base_ctype}; charset=utf-8"
    style_params = {"raw": "true"}

    try:
        # POST inicial ainda usa a session
        with open(sld_path, "rb") as fh_post:
            r_post = session.post(
                f"{GS_URL}/rest/workspaces/{WORKSPACE}/styles",
                params={"name": layer, **style_params}, data=fh_post, headers={"Content-Type": ctype_with_charset})

        if r_post.status_code == 201:
            print(f"✅ Estilo '{layer}' criado via POST com sucesso.")
        elif (r_post.status_code == 403 and "already exists" in r_post.text.lower()) or r_post.status_code == 409:
            reason_text = f"HTTP {r_post.status_code} - {r_post.reason}" + (" (Mensagem: Estilo já existe)" if "already exists" in r_post.text.lower() else "")
            print(f"ℹ️ Estilo '{layer}' já existe ({reason_text}). Tentando atualizar via PUT (sem session).")
            
            with open(sld_path, "rb") as fh_put:
                sld_bytes_content = fh_put.read()

                # Cabeçalhos para o PUT, incluindo autenticação Basic manualmente
                headers_for_put = {
                    "Content-Type": ctype_with_charset,
                    "Accept": "*/*",
                    "Authorization": requests.auth._basic_auth_str(GS_USER, GS_PASS) # Autenticação manual
                }
                

                # Usando requests.put diretamente, SEM o objeto session
                r_put = requests.put(
                    f"{GS_URL}/rest/workspaces/{WORKSPACE}/styles/{layer}",
                    params=style_params,
                    data=sld_bytes_content,
                    headers=headers_for_put
                )
            
            if r_put.status_code not in (200, 201):
                raise RuntimeError(f"Falha ao sobrescrever estilo '{layer}' via PUT (sem session) – HTTP {r_put.status_code}\n{r_put.text}")
            else:
                print(f"✅ Estilo '{layer}' atualizado via PUT (sem session) com sucesso.")
        else:
            raise RuntimeError(f"Falha ao criar/processar estilo '{layer}' via POST – HTTP {r_post.status_code} ({r_post.reason})\nResposta GeoServer:\n{r_post.text}")

    except FileNotFoundError: raise RuntimeError(f"ERRO FATAL: Arquivo SLD não encontrado: {sld_path}")
    except Exception as e: raise RuntimeError(f"Erro inesperado durante o upload do estilo '{layer}': {type(e).__name__} - {e}")

    # Definir estilo padrão ainda usa a session
    print(f"ℹ️ Definindo '{layer}' como estilo padrão para a camada '{WORKSPACE}:{layer}'.")
    r_default_style = session.put(
        f"{GS_URL}/rest/layers/{WORKSPACE}:{layer}",
        json={"layer": {"defaultStyle": {"name": layer}}}, headers={"Content-Type": "application/json"})
    if r_default_style.status_code == 200: print(f"✅ Estilo padrão para '{layer}' definido com sucesso.")
    else: print(f"⚠️ Falha ao definir estilo padrão para '{layer}' – HTTP {r_default_style.status_code} ({r_default_style.reason})\nResposta GeoServer:\n{r_default_style.text}")

# ----------------- Loop principal --------------------------------
if not zip_paths:
    print("Nenhum arquivo ZIP encontrado no diretório de shapes. Encerrando.")
else:
    for z in tqdm.tqdm(zip_paths, desc="Processando Camadas"):
        layer_name = z.stem
        try:
            upload_zip(z) # Usa session
            if layer_name in sld_map:
                try: upload_style(layer_name, sld_map[layer_name]) # POST usa session, PUT usa requests.put direto
                except RuntimeError as e_style: print(f"\n❌ Erro ao processar estilo para {layer_name}: {e_style}\n")
            else: print(f" ⚠  SLD '{layer_name}.sld' não encontrado – será usado o estilo default do GeoServer (se houver).")
        except RuntimeError as e_zip: print(f"\n❌ Erro ao processar camada {z.name}: {e_zip}\n")
        except Exception as e_geral: print(f"\n❌ ERRO INESPERADO GERAL ao processar {z.name}: {type(e_geral).__name__} - {e_geral}\n")

print("\n✅  Processamento Concluído – verifique no GeoServer (ex: Layer Preview)")
