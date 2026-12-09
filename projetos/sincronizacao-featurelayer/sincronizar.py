import arcpy
import os
from arcgis.gis import GIS
from arcgis.features import FeatureLayer
from datetime import datetime
import math

# ============================================================
# CONFIGURAÇÕES
# ============================================================

GDB_LOCAL = os.environ["GIS_BASE"]

FC_LOCAL = os.environ["GIS_CAMADA"]

NOME_CAMADA_PUBLICADA_NO_MAPA = os.environ["GIS_DESTINO"]

CAMPO_CHAVE_LOCAL = os.getenv("GIS_CHAVE_LOCAL", "codigo")
CAMPO_CHAVE_WEB = os.getenv("GIS_CHAVE_WEB", "codigo")

CAMPO_VALOR_LOCAL = os.getenv("GIS_VALOR_LOCAL", "quantidade")
CAMPO_VALOR_WEB = os.getenv("GIS_VALOR_WEB", "quantidade")

TIPO_CAMPO_WEB = "esriFieldTypeDouble"

TAMANHO_LOTE_QUERY = 1000
TAMANHO_LOTE_UPDATE = 500

# ============================================================
# FUNÇÕES
# ============================================================

def log(msg):
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{agora}] {msg}")


def normalizar_nome_campo(nome):
    return str(nome).strip().lower()


def normalizar_chave(valor):
    if valor is None:
        return None

    texto = str(valor).strip()

    if texto == "":
        return None

    if texto.endswith(".0"):
        texto = texto[:-2]

    texto = texto.replace(" ", "")
    texto = texto.replace("\u200b", "")
    texto = texto.replace("\ufeff", "")

    return texto


def valor_numerico(valor):
    if valor is None:
        return None

    try:
        if isinstance(valor, float) and math.isnan(valor):
            return None
    except:
        pass

    try:
        return float(valor)
    except:
        return None


def pegar_nome_real_campo_arcpy(dataset, nome_campo):
    nome_ref = normalizar_nome_campo(nome_campo)

    for campo in arcpy.ListFields(dataset):
        if normalizar_nome_campo(campo.name) == nome_ref:
            return campo.name

    return None


def pegar_nome_real_campo_web(fields, nome_campo):
    nome_ref = normalizar_nome_campo(nome_campo)

    for field in fields:
        if normalizar_nome_campo(field["name"]) == nome_ref:
            return field["name"]

    return None


def encontrar_camada_aberta(nome_camada):
    aprx = arcpy.mp.ArcGISProject("CURRENT")
    nome_ref = normalizar_nome_campo(nome_camada)

    for mapa in aprx.listMaps():
        for lyr in mapa.listLayers():
            if normalizar_nome_campo(lyr.name) == nome_ref:
                return lyr

    return None


def chunks(lista, tamanho):
    for i in range(0, len(lista), tamanho):
        yield lista[i:i + tamanho]


# ============================================================
# PROCESSO PRINCIPAL
# ============================================================

log("Iniciando atualização da Feature Layer usando chave como chave")

arcpy.env.workspace = GDB_LOCAL
arcpy.env.overwriteOutput = True

# ============================================================
# ETAPA 1 - VALIDAR FC LOCAL
# ============================================================

fc_local_path = os.path.join(GDB_LOCAL, FC_LOCAL)

if not arcpy.Exists(fc_local_path):
    raise Exception(f"FC local não encontrada: {fc_local_path}")

campo_chave_local_real = pegar_nome_real_campo_arcpy(fc_local_path, CAMPO_CHAVE_LOCAL)
campo_valor_local_real = pegar_nome_real_campo_arcpy(fc_local_path, CAMPO_VALOR_LOCAL)

if not campo_chave_local_real:
    raise Exception(f"Campo chave não encontrado na FC local: {CAMPO_CHAVE_LOCAL}")

if not campo_valor_local_real:
    raise Exception(f"Campo valor não encontrado na FC local: {CAMPO_VALOR_LOCAL}")

log(f"FC local encontrada: {fc_local_path}")
log(f"Campo chave local validado: {campo_chave_local_real}")
log(f"Campo valor local validado: {campo_valor_local_real}")

# ============================================================
# ETAPA 2 - MONTAR DICIONÁRIO DA FC LOCAL
# chave -> valor
# ============================================================

log("Lendo FC local e montando dicionário chave -> valor...")

dict_local = {}

total_local = 0
chave_local_vazia = 0
quantidade_nula = 0
duplicados_local = 0

with arcpy.da.SearchCursor(fc_local_path, [campo_chave_local_real, campo_valor_local_real]) as cursor:
    for codigo_local, valor_final in cursor:
        total_local += 1

        chave = normalizar_chave(codigo_local)

        if chave is None:
            chave_local_vazia += 1
            continue

        valor = valor_numerico(valor_final)

        if valor is None:
            quantidade_nula += 1

        if chave in dict_local:
            duplicados_local += 1

        dict_local[chave] = valor

log(f"Total de registros lidos na FC local: {total_local}")
log(f"Chaves chave válidas na local: {len(dict_local)}")
log(f"Chaves vazias na local: {chave_local_vazia}")
log(f"valor nulo na local: {quantidade_nula}")
log(f"chave duplicado na local: {duplicados_local}")

if len(dict_local) == 0:
    raise Exception("Nenhuma chave chave válida foi encontrada na FC local.")

# ============================================================
# ETAPA 3 - PEGAR CAMADA PUBLICADA ABERTA NO ARCGIS PRO
# ============================================================

log("Procurando camada publicada aberta no ArcGIS Pro...")

lyr_publicada = encontrar_camada_aberta(NOME_CAMADA_PUBLICADA_NO_MAPA)

if lyr_publicada is None:
    raise Exception(f"Camada publicada não encontrada no mapa: {NOME_CAMADA_PUBLICADA_NO_MAPA}")

if not lyr_publicada.supports("DATASOURCE"):
    raise Exception("A camada encontrada não possui DataSource acessível.")

web_layer_url = lyr_publicada.dataSource

if "FeatureServer" not in web_layer_url:
    raise Exception(f"A camada encontrada não parece ser Feature Layer hospedada: {web_layer_url}")

log(f"Camada publicada encontrada: {lyr_publicada.name}")
log(f"URL usada: {web_layer_url}")

# ============================================================
# ETAPA 4 - CONECTAR NA FEATURE LAYER
# ============================================================

log("Conectando ao portal ativo do ArcGIS Pro...")

gis = GIS("pro")
fl = FeatureLayer(web_layer_url, gis=gis)

props = fl.properties
oid_field = props.objectIdField
fields_web = list(props.fields)

campo_chave_web_real = pegar_nome_real_campo_web(fields_web, CAMPO_CHAVE_WEB)
campo_valor_web_real = pegar_nome_real_campo_web(fields_web, CAMPO_VALOR_WEB)

if not campo_chave_web_real:
    raise Exception(f"Campo chave não encontrado na camada publicada: {CAMPO_CHAVE_WEB}")

log(f"Campo OBJECTID da camada publicada: {oid_field}")
log(f"Campo chave web validado: {campo_chave_web_real}")

# ============================================================
# ETAPA 5 - CRIAR CAMPO valor NA CAMADA PUBLICADA
# ============================================================

if not campo_valor_web_real:
    log(f"Campo {CAMPO_VALOR_WEB} não existe na camada publicada. Criando campo...")

    novo_campo = {
        "fields": [
            {
                "name": CAMPO_VALOR_WEB,
                "type": TIPO_CAMPO_WEB,
                "alias": CAMPO_VALOR_WEB,
                "nullable": True,
                "editable": True
            }
        ]
    }

    resultado = fl.manager.add_to_definition(novo_campo)

    log(f"Resultado da criação do campo: {resultado}")

    fl = FeatureLayer(web_layer_url, gis=gis)
    props = fl.properties
    oid_field = props.objectIdField
    fields_web = list(props.fields)

    campo_valor_web_real = pegar_nome_real_campo_web(fields_web, CAMPO_VALOR_WEB)

    if not campo_valor_web_real:
        raise Exception(f"O campo {CAMPO_VALOR_WEB} foi solicitado, mas não apareceu na camada publicada.")

    log(f"Campo criado com sucesso na camada publicada: {campo_valor_web_real}")

else:
    log(f"Campo valor já existe na camada publicada: {campo_valor_web_real}")

# ============================================================
# ETAPA 6 - PEGAR OBJECTIDS REAIS DA CAMADA PUBLICADA
# Isso é só para consultar/atualizar com segurança.
# A chave continua sendo chave.
# ============================================================

log("Buscando lista real de OBJECTIDs da camada publicada...")

ids_result = fl.query(
    where="1=1",
    return_ids_only=True
)

object_ids = ids_result.get("objectIds", [])

if not object_ids:
    raise Exception("Nenhum OBJECTID foi retornado pela camada publicada.")

object_ids = sorted(list(set(object_ids)))

log(f"Total de OBJECTIDs únicos na camada publicada: {len(object_ids)}")

# ============================================================
# ETAPA 7 - CONSULTAR REGISTROS DA PUBLICADA POR OBJECTID
# Evita bug de paginação / duplicação da consulta completa.
# ============================================================

log("Consultando registros da camada publicada por OBJECTID em lotes...")

features_web = []

for idx, lote_ids in enumerate(chunks(object_ids, TAMANHO_LOTE_QUERY), start=1):
    ids_txt = ",".join(str(x) for x in lote_ids)

    q = fl.query(
        object_ids=ids_txt,
        out_fields=f"{oid_field},{campo_chave_web_real}",
        return_geometry=False
    )

    features_web.extend(q.features)

    log(f"Lote query {idx}: {len(q.features)} registros consultados")

log(f"Total de registros consultados na publicada: {len(features_web)}")

oids_consultados = [f.attributes.get(oid_field) for f in features_web]
oids_unicos_consultados = set(oids_consultados)

log(f"OBJECTIDs únicos consultados: {len(oids_unicos_consultados)}")

if len(oids_unicos_consultados) != len(object_ids):
    log("ATENÇÃO: quantidade de OBJECTIDs consultados diferente da lista original.")
    log(f"Esperado: {len(object_ids)}")
    log(f"Obtido: {len(oids_unicos_consultados)}")

# ============================================================
# ETAPA 8 - PREPARAR UPDATES
# AQUI O MATCH É FEITO PELO chave
# ============================================================

log("Preparando atualizações usando chave como chave...")

updates = []

total_web = 0
sem_chave_web = 0
sem_match = 0
com_match = 0
valor_nulo_atualizado = 0

for feat in features_web:
    total_web += 1

    attrs = feat.attributes

    oid = attrs.get(oid_field)
    codigo_local_web = attrs.get(campo_chave_web_real)

    chave_web = normalizar_chave(codigo_local_web)

    if chave_web is None:
        sem_chave_web += 1
        continue

    if chave_web not in dict_local:
        sem_match += 1
        continue

    valor_final = dict_local[chave_web]

    if valor_final is None:
        valor_nulo_atualizado += 1

    updates.append({
        "attributes": {
            oid_field: oid,
            campo_valor_web_real: valor_final
        }
    })

    com_match += 1

log(f"Total de registros avaliados na publicada: {total_web}")
log(f"Registros com match por chave: {com_match}")
log(f"Registros sem chave na publicada: {sem_chave_web}")
log(f"Registros sem correspondência na local: {sem_match}")
log(f"Registros que receberão valor nulo da local: {valor_nulo_atualizado}")
log(f"Total preparado para atualização: {len(updates)}")

if len(updates) == 0:
    raise Exception("Nenhum registro preparado para atualização. Processo interrompido.")

# ============================================================
# ETAPA 9 - ATUALIZAR FEATURE LAYER EM LOTES
# ============================================================

log("Atualizando camada publicada em lotes...")

total_sucesso = 0
total_erro = 0

for idx, lote in enumerate(chunks(updates, TAMANHO_LOTE_UPDATE), start=1):
    resultado = fl.edit_features(updates=lote)

    update_results = resultado.get("updateResults", [])

    sucesso_lote = sum(1 for r in update_results if r.get("success") is True)
    erro_lote = len(update_results) - sucesso_lote

    total_sucesso += sucesso_lote
    total_erro += erro_lote

    log(f"Lote update {idx}: {sucesso_lote} sucesso, {erro_lote} erro")

    if erro_lote > 0:
        for r in update_results:
            if not r.get("success"):
                log(f"Erro no OBJECTID {r.get('objectId')}: {r}")

# ============================================================
# FINAL
# ============================================================

log("Processo finalizado")
log(f"Total atualizado com sucesso: {total_sucesso}")
log(f"Total com erro: {total_erro}")
log(f"Campo atualizado na camada publicada: {campo_valor_web_real}")
