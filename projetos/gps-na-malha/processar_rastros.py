import arcpy
import os
import math
import gc
import tempfile
import shutil

from uuid import uuid4
from collections import Counter
from datetime import datetime

# ==========================================
# CONFIGURAÇÕES
# ==========================================

GDB = os.environ["GIS_TEMP_GDB"]

ENTRADA = os.environ["GIS_RASTROS"]

MALHA = os.environ["GIS_VIAS"]

SAIDA = os.environ["GIS_SAIDA"]

CAMPO_ROTA = "ORIG_FID"
CAMPO_SEQ = "ORIG_SEQ"
CAMPO_TEMPO = "SNAP_DT"

TOLERANCIA = os.getenv("GIS_RAIO", "50 Meters")
CONECTIVIDADE = "ROAD_ID FROM_NODE TO_NODE"
DIRECAO = "oneway F T B #"

SR = arcpy.SpatialReference(int(os.environ["GIS_EPSG"]))

def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)

def fmt(valor):
    return f"{valor:,}".replace(",", ".")

# ==========================================
# VALIDAR ENTRADAS
# ==========================================

for camada, tipo in [(ENTRADA, "Point"), (MALHA, "Polyline")]:

    if not arcpy.Exists(camada):
        raise RuntimeError(f"Camada não encontrada: {camada}")

    desc = arcpy.Describe(camada)

    if desc.spatialReference.factoryCode != SR.factoryCode:
        raise RuntimeError(f"Camada fora do EPSG {SR.factoryCode}: {camada}")

    if desc.shapeType != tipo:
        raise RuntimeError(f"Geometria incompatível: {camada}")

if arcpy.Exists(SAIDA):
    raise RuntimeError("A camada de saída já existe.")

campos = {f.name.upper() for f in arcpy.ListFields(ENTRADA)}

for campo in [CAMPO_ROTA, CAMPO_SEQ, "LINHA_SENT", "ORIG_LEN"]:
    if campo.upper() not in campos:
        raise RuntimeError(f"Campo ausente: {campo}")

if CAMPO_TEMPO.upper() in campos:
    raise RuntimeError("Campo temporal já existente na entrada.")

campos_malha = {
    f.name.upper() for f in arcpy.ListFields(MALHA)
}

for campo in ["ROAD_ID", "FROM_NODE", "TO_NODE", "ONEWAY"]:
    if campo not in campos_malha:
        raise RuntimeError(f"Campo ausente na malha: {campo}")

# ==========================================
# FUNÇÃO DE VALIDAÇÃO
# ==========================================

def validar(dataset, resultado_snap=False):

    contagem = Counter()
    status = Counter()
    saltos = Counter()

    campos_cursor = [
        CAMPO_ROTA,
        CAMPO_SEQ,
        "SHAPE@XY"
    ]

    if resultado_snap:
        campos_cursor.append("MatchStatus")

    rota_anterior = None
    xy_anterior = None

    with arcpy.da.SearchCursor(
        dataset,
        campos_cursor,
        sql_clause=(
            None,
            f"ORDER BY {CAMPO_ROTA}, {CAMPO_SEQ}"
        )
    ) as cursor:

        for row in cursor:

            rota, seq, xy = row[:3]

            if rota is None or seq is None:
                raise RuntimeError("Identificador ou sequência nula.")

            if xy is None or any(
                v is None or not math.isfinite(v)
                for v in xy
            ):
                raise RuntimeError(f"Geometria inválida: {rota}")

            contagem[rota] += 1

            if seq != contagem[rota]:
                raise RuntimeError(
                    f"Sequência inválida ou duplicada: "
                    f"rota {rota}, sequência {seq}"
                )

            if resultado_snap:

                situacao = str(row[3]).strip().upper()

                if situacao not in {"M", "U"}:
                    raise RuntimeError(
                        f"MatchStatus inesperado: {situacao}"
                    )

                status[situacao] += 1

            elif rota == rota_anterior:

                distancia = math.hypot(
                    xy[0] - xy_anterior[0],
                    xy[1] - xy_anterior[1]
                )

                if distancia > 25:
                    saltos[rota] += 1

            rota_anterior = rota
            xy_anterior = xy

    return contagem, status, saltos

# ==========================================
# PROCESSAMENTO
# ==========================================

tag = uuid4().hex[:8]

TEMP_PONTOS = os.path.join(GDB, f"TMP_SNAP_PONTOS_{tag}")
TEMP_SNAP = os.path.join(GDB, f"TMP_SNAP_RESULTADO_{tag}")

PASTA_TEMP = tempfile.mkdtemp(prefix="snap_rotas_")

ARQUIVO_LYRX = os.path.join(
    PASTA_TEMP, "ROTAS_TIME.lyrx"
)

NOME_LAYER = f"ROTAS_TIME_{tag}"

layer = None
layerfile = None
resultado = None

try:

    with arcpy.EnvManager(
        workspace=GDB,
        scratchWorkspace=GDB,
        outputCoordinateSystem=SR,
        overwriteOutput=False,
        addOutputsToMap=False,
        extent=None
    ):

        # ==================================
        # 1. VALIDAR PONTOS
        # ==================================

        log("ETAPA 1/6 - Validando pontos e sequências...")

        contagem_original, _, saltos = validar(ENTRADA)

        total_original = sum(contagem_original.values())

        if not total_original:
            raise RuntimeError("Camada de entrada vazia.")

        if any(n < 2 for n in contagem_original.values()):
            raise RuntimeError("Existem rotas com menos de dois pontos.")

        log(f"Rotas: {fmt(len(contagem_original))}")
        log(f"Pontos: {fmt(total_original)}")
        log(f"Rotas com saltos acima de 25 m: {len(saltos)}")

        if saltos:
            log("ATENÇÃO: possíveis descontinuidades nas rotas.")
            log(f"ORIG_FID: {sorted(saltos)}")

        # ==================================
        # 2. CRIAR CÓPIA TEMPORÁRIA
        # ==================================

        log("ETAPA 2/6 - Criando cópia temporária...")

        arcpy.management.CopyFeatures(
            ENTRADA, TEMP_PONTOS
        )

        arcpy.management.AddField(
            TEMP_PONTOS,
            CAMPO_TEMPO,
            "DATE"
        )

        # ==================================
        # 3. CRIAR HORÁRIOS ARTIFICIAIS
        # ==================================

        log("ETAPA 3/6 - Calculando horários artificiais...")

        codigo = """
from datetime import datetime, timedelta

def gerar_data(seq):
    return datetime(2020, 1, 1) + timedelta(
        seconds=(seq - 1) * 2
    )
"""

        arcpy.management.CalculateField(
            in_table=TEMP_PONTOS,
            field=CAMPO_TEMPO,
            expression=f"gerar_data(!{CAMPO_SEQ}!)",
            expression_type="PYTHON3",
            code_block=codigo
        )

        # ==================================
        # 4. HABILITAR TIME
        # ==================================

        log("ETAPA 4/6 - Habilitando Time na camada...")

        arcpy.management.MakeFeatureLayer(
            TEMP_PONTOS, NOME_LAYER
        )

        arcpy.management.SaveToLayerFile(
            NOME_LAYER,
            ARQUIVO_LYRX,
            "ABSOLUTE"
        )

        arcpy.management.Delete(NOME_LAYER)

        layerfile = arcpy.mp.LayerFile(ARQUIVO_LYRX)
        layer = layerfile.listLayers()[0]

        layer.enableTime(
            startTimeField=CAMPO_TEMPO
        )

        if not layer.isTimeEnabled:
            raise RuntimeError("Não foi possível habilitar Time.")

        # ==================================
        # 5. EXECUTAR SNAP TRACKS
        # ==================================

        log("ETAPA 5/6 - Executando Snap Tracks...")
        log(f"Tolerância: {TOLERANCIA}")
        log(f"Processando {fmt(total_original)} pontos...")

        resultado = arcpy.gapro.SnapTracks(
            input_points=layer,
            input_lines=MALHA,
            out_feature_class=TEMP_SNAP,
            track_fields=CAMPO_ROTA,
            search_distance=TOLERANCIA,
            connectivity_field_matching=CONECTIVIDADE,
            line_fields_to_include=None,
            distance_method="PLANAR",
            direction_value_matching=DIRECAO,
            output_mode="ALL_FEATURES"
        )

        print(resultado.getMessages())

        resultado = None

        # ==================================
        # 6. VALIDAR RESULTADO
        # ==================================

        log("ETAPA 6/6 - Validando resultado...")

        contagem_snap, status, _ = validar(
            TEMP_SNAP,
            resultado_snap=True
        )

        if contagem_original != contagem_snap:
            raise RuntimeError(
                "Divergência entre os pontos de entrada e saída."
            )

        campos_saida = {
            f.name.upper()
            for f in arcpy.ListFields(TEMP_SNAP)
        }

        for campo in ["ORIG_FID", "ORIG_SEQ", "LINHA_SENT", "ORIG_LEN"]:
            if campo not in campos_saida:
                raise RuntimeError(f"Campo ausente na saída: {campo}")

        arcpy.management.Rename(
            TEMP_SNAP, SAIDA
        )

        total_snap = sum(contagem_snap.values())

        ajustados = status["M"]
        nao_ajustados = status["U"]

        percentual = 100 * ajustados / total_original

        # ==================================
        # RESUMO FINAL
        # ==================================

        print("\n" + "=" * 65)
        print("RESULTADO FINAL - SNAP TRACKS")
        print("=" * 65)

        print(f"Rotas processadas:    {fmt(len(contagem_snap))}")
        print(f"Pontos originais:     {fmt(total_original)}")
        print(f"Pontos na saída:      {fmt(total_snap)}")
        print(f"Pontos ajustados:     {fmt(ajustados)}")
        print(f"Pontos não ajustados: {fmt(nao_ajustados)}")
        print(f"Percentual de ajuste: {percentual:.2f}%")

        print("\nSEQUÊNCIAS VALIDADAS COM SUCESSO!")
        print("CAMADA ORIGINAL PRESERVADA!")

        print(f"\nCamada criada:\n{SAIDA}")
        print("=" * 65)

except Exception as erro:

    log(f"ERRO: {erro}")
    raise

finally:

    resultado = None
    layer = None
    layerfile = None

    gc.collect()

    # Excluir somente temporários desta execução
    for temporario in [NOME_LAYER, TEMP_PONTOS]:

        if arcpy.Exists(temporario):

            try:
                arcpy.management.Delete(temporario)

            except Exception:
                log(f"Temporário preservado: {temporario}")

    if arcpy.Exists(TEMP_SNAP):
        log(f"Resultado temporário preservado: {TEMP_SNAP}")

    shutil.rmtree(PASTA_TEMP, ignore_errors=True)
