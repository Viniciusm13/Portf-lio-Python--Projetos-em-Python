import arcpy
import os
import re
import time
import threading
import traceback

from datetime import datetime
from contextlib import contextmanager


arcpy.env.overwriteOutput = True

try:
    arcpy.env.addOutputsToMap = False
except Exception:
    pass


# =====================================================================
# CONFIGURE AQUI — INPUTS OBRIGATÓRIOS
# =====================================================================

# 1. Network Dataset já construído
NETWORK_DATASET = os.environ["GIS_REDE"]


# Estes pontos serão as Facilities.
FC_PONTOS_LINHAS = os.environ["GIS_DESTINOS"]


# Estes pontos serão os Incidents.
FC_CENTROIDES = os.environ["GIS_ORIGENS"]


# 4. Campo que identifica o município
CAMPO_ID_MUNICIPIO = os.getenv("GIS_CHAVE", "codigo")


# 5. Geodatabase onde os resultados serão criados
GDB_SAIDA = os.environ["GIS_SAIDA"]


# Nome exato do modo de viagem existente no Network Dataset
NOME_MODO_VIAGEM = os.environ["GIS_MODO"]


# =====================================================================
# CONFIGURAÇÕES DE LOCALIZAÇÃO
# =====================================================================

# Distância máxima entre um ponto candidato e a rede
RAIO_DESTINOS_M = float(os.getenv("GIS_RAIO_DESTINOS_M", "100"))
TOLERANCIA_PONTOS = f"{RAIO_DESTINOS_M} Meters"


# Distância máxima entre um centroide e a rede
RAIO_ORIGENS_M = float(os.getenv("GIS_RAIO_ORIGENS_M", "100"))
TOLERANCIA_CENTROIDES = f"{RAIO_ORIGENS_M} Meters"


# True:
#
# Essa operação adiciona campos diretamente à FC de pontos:
# SourceID, SourceOID, PosAlong, SideOfEdge, SnapX, SnapY etc.
PRECALCULAR_PONTOS = False


# True:
# recalcula mesmo que os campos de localização já existam.
#
# False:
# reutiliza os campos existentes.
#
# Use True se a rede ou a geometria dos pontos tiver sido alterada.
RECALCULAR_PONTOS = False


# Intervalo dos logs durante operações demoradas
INTERVALO_LOG_SEGUNDOS = 60


# =====================================================================
# NOMES DAS SAÍDAS
# =====================================================================

FC_ROTAS = os.path.join(
    GDB_SAIDA,
    "ROTAS_MUNICIPIOS_MENOR_DISTANCIA"
)

FC_PONTOS_ESCOLHIDOS = os.path.join(
    GDB_SAIDA,
    "PONTOS_ESCOLHIDOS_MENOR_ROTA"
)

FC_CENTROIDES_STATUS = os.path.join(
    GDB_SAIDA,
    "CENTROIDES_STATUS_CLOSEST_FACILITY"
)


# =====================================================================
# CONTROLE DE LOG
# =====================================================================

INICIO_SCRIPT = time.perf_counter()


def formatar_duracao(segundos):
    """
    Converte segundos para HH:MM:SS.
    """

    segundos = int(segundos)

    horas, resto = divmod(segundos, 3600)
    minutos, segundos = divmod(resto, 60)

    return (
        f"{horas:02d}:"
        f"{minutos:02d}:"
        f"{segundos:02d}"
    )


def log(mensagem="", nivel="INFO"):
    """
    Imprime data, hora e tempo decorrido.
    """

    agora = datetime.now().strftime(
        "%d/%m/%Y %H:%M:%S"
    )

    decorrido = formatar_duracao(
        time.perf_counter() - INICIO_SCRIPT
    )

    prefixo = (
        f"[{agora}] "
        f"[+{decorrido}] "
        f"[{nivel}]"
    )

    texto = str(mensagem)

    linhas = texto.splitlines() or [""]

    for linha in linhas:

        print(
            f"{prefixo} {linha}",
            flush=True
        )


def log_bloco(titulo):
    """
    Imprime o título de uma etapa.
    """

    log("=" * 95)
    log(titulo)
    log("=" * 95)


@contextmanager
def acompanhar_etapa(nome):
    """
    Mostra um log periódico enquanto uma operação demorada está rodando.

    A thread criada aqui apenas imprime mensagens.
    Ela não executa nenhuma operação ArcPy.
    """

    inicio_etapa = time.perf_counter()
    parar = threading.Event()
    concluida = False

    log(f"INÍCIO: {nome}")

    def emitir_andamento():

        while not parar.wait(
            INTERVALO_LOG_SEGUNDOS
        ):

            duracao = formatar_duracao(
                time.perf_counter() - inicio_etapa
            )

            log(
                f"EM EXECUÇÃO: {nome} | "
                f"duração da etapa: {duracao}"
            )

    thread = threading.Thread(
        target=emitir_andamento,
        daemon=True
    )

    thread.start()

    try:

        yield
        concluida = True

    finally:

        parar.set()
        thread.join(timeout=2)

        duracao = formatar_duracao(
            time.perf_counter() - inicio_etapa
        )

        if concluida:

            log(
                f"FIM: {nome} | "
                f"duração: {duracao}"
            )

        else:

            log(
                f"ETAPA INTERROMPIDA: {nome} | "
                f"duração: {duracao}",
                nivel="ERRO"
            )


# =====================================================================
# FUNÇÕES AUXILIARES
# =====================================================================

def validar_dataset(caminho, descricao):
    """
    Verifica se um dataset existe.
    """

    if not arcpy.Exists(caminho):

        raise FileNotFoundError(
            f"{descricao} não encontrado:\n"
            f"{caminho}"
        )


def apagar_se_existir(caminho):
    """
    Apaga uma saída anterior.
    """

    if arcpy.Exists(caminho):

        log(
            f"Apagando saída anterior: {caminho}"
        )

        arcpy.management.Delete(
            caminho
        )


def localizar_campo(dataset, nome_campo):
    """
    Localiza o nome real de um campo ignorando maiúsculas
    e minúsculas.
    """

    campos = {
        campo.name.upper(): campo.name
        for campo in arcpy.ListFields(dataset)
    }

    if nome_campo.upper() not in campos:

        raise ValueError(
            f"O campo '{nome_campo}' não existe em:\n"
            f"{dataset}\n\n"
            f"Campos encontrados:\n"
            f"{', '.join(campos.values())}"
        )

    return campos[nome_campo.upper()]


def validar_tipo_geometria(dataset, tipo_esperado):
    """
    Confere o tipo geométrico.
    """

    tipo_encontrado = (
        arcpy.Describe(dataset)
        .shapeType
        .upper()
    )

    if tipo_encontrado != tipo_esperado.upper():

        raise ValueError(
            f"Tipo geométrico incorreto em:\n"
            f"{dataset}\n\n"
            f"Esperado: {tipo_esperado}\n"
            f"Encontrado: {tipo_encontrado}"
        )


def normalizar_identificador(valor):
    """
    Converte CD_IBGE para texto.

    Exemplos:
    101     -> 101
    101.0   -> 101
    '101'   -> 101
    """

    if valor is None:
        return None

    texto = str(valor).strip()

    texto = re.sub(
        r"\.0+$",
        "",
        texto
    )

    if not texto:
        return None

    return texto


def possui_campos_localizacao(dataset):
    """
    Confere se os campos principais de localização já existem.
    """

    campos = {
        campo.name.upper()
        for campo in arcpy.ListFields(dataset)
    }

    obrigatorios = {
        "SOURCEID",
        "SOURCEOID",
        "POSALONG",
        "SIDEOFEDGE"
    }

    return obrigatorios.issubset(
        campos
    )


def criar_layer_network_dataset():
    """
    Cria uma referência temporária para o Network Dataset.

    Usar uma layer evita abrir o Network Dataset repetidamente.
    """

    nome_layer = (
        f"ND_TEMP_{int(time.time())}"
    )

    resultado = arcpy.na.MakeNetworkDatasetLayer(
        NETWORK_DATASET,
        nome_layer
    )

    return resultado.getOutput(0)


def obter_modo_viagem(camada_rede):
    """
    Localiza o modo de viagem sem diferenciar
    maiúsculas e minúsculas.
    """

    modos = arcpy.nax.GetTravelModes(
        camada_rede
    )

    for nome, modo in modos.items():

        if (
            nome.strip().upper()
            ==
            NOME_MODO_VIAGEM.strip().upper()
        ):

            return nome, modo

    disponiveis = "\n".join(
        f" - {nome}"
        for nome in sorted(modos.keys())
    )

    raise ValueError(
        f"O modo de viagem '{NOME_MODO_VIAGEM}' "
        f"não existe no Network Dataset.\n\n"
        f"Modos encontrados:\n"
        f"{disponiveis}"
    )


def preparar_centroides_temporarios():
    """
    Cria uma cópia temporária dos centroides e adiciona um
    campo texto para o CD_IBGE.

    A camada original de centroides não é alterada.
    """

    nome_temporario = (
        f"centroides_cf_{int(time.time())}"
    )

    fc_temporaria = os.path.join(
        "in_memory",
        nome_temporario
    )

    arcpy.management.CopyFeatures(
        FC_CENTROIDES,
        fc_temporaria
    )

    campo_origem = localizar_campo(
        fc_temporaria,
        CAMPO_ID_MUNICIPIO
    )

    campo_id = "NA_CF_ID"

    campos = {
        campo.name.upper(): campo
        for campo in arcpy.ListFields(
            fc_temporaria
        )
    }

    if campo_id.upper() in campos:

        campo_existente = campos[
            campo_id.upper()
        ]

        if campo_existente.type != "String":

            arcpy.management.DeleteField(
                fc_temporaria,
                campo_existente.name
            )

            arcpy.management.AddField(
                fc_temporaria,
                campo_id,
                "TEXT",
                field_length=50
            )

    else:

        arcpy.management.AddField(
            fc_temporaria,
            campo_id,
            "TEXT",
            field_length=50
        )

    total_vazios = 0
    total_atualizados = 0

    with arcpy.da.UpdateCursor(
        fc_temporaria,
        [
            campo_origem,
            campo_id
        ]
    ) as cursor:

        for linha in cursor:

            valor = normalizar_identificador(
                linha[0]
            )

            if valor is None:

                total_vazios += 1
                continue

            linha[1] = valor
            cursor.updateRow(linha)

            total_atualizados += 1

    if total_vazios > 0:

        raise ValueError(
            f"Foram encontrados {total_vazios:,} "
            f"centroides sem CD_IBGE válido."
        )

    log(
        f"Centroides preparados: "
        f"{total_atualizados:,}"
    )

    return fc_temporaria, campo_id


def calcular_localizacoes(
    dataset,
    camada_rede,
    tolerancia,
    modo_viagem
):
    """
    Calcula a posição dos pontos sobre o Network Dataset.
    """

    arcpy.na.CalculateLocations(
        in_point_features=dataset,
        in_network_dataset=camada_rede,
        search_tolerance=tolerancia,
        travel_mode=modo_viagem
    )


def contar_localizacoes(dataset):
    """
    Conta pontos localizados e não localizados por SourceID.
    """

    campos = {
        campo.name.upper(): campo.name
        for campo in arcpy.ListFields(dataset)
    }

    if "SOURCEID" not in campos:

        return None, None

    campo_source = campos["SOURCEID"]

    localizados = 0
    nao_localizados = 0

    with arcpy.da.SearchCursor(
        dataset,
        [campo_source]
    ) as cursor:

        for (source_id,) in cursor:

            if (
                source_id is None
                or source_id < 0
            ):

                nao_localizados += 1

            else:

                localizados += 1

    return (
        localizados,
        nao_localizados
    )


def imprimir_localizacoes(dataset, descricao):
    """
    Imprime a conferência das localizações.
    """

    localizados, nao_localizados = (
        contar_localizacoes(dataset)
    )

    if localizados is None:

        log(
            f"{descricao}: campos de localização "
            f"não encontrados.",
            nivel="AVISO"
        )

        return

    log(
        f"{descricao} localizados: "
        f"{localizados:,}"
    )

    log(
        f"{descricao} não localizados: "
        f"{nao_localizados:,}",
        nivel=(
            "AVISO"
            if nao_localizados > 0
            else "INFO"
        )
    )


def imprimir_mensagens_solver(resultado):
    """
    Imprime todas as mensagens do solver.
    """

    mensagens = resultado.solverMessages(
        arcpy.nax.MessageSeverity.All
    )

    if not mensagens:
        return

    log_bloco(
        "MENSAGENS DO SOLVER"
    )

    for mensagem in mensagens:

        log(
            str(mensagem),
            nivel="SOLVER"
        )


def copiar_pontos_escolhidos(
    fc_rotas,
    fc_saida
):
    """
    Lê FacilityOID da camada de rotas e copia da FC original
    somente os pontos escolhidos.

    A saída mantém todos os atributos originais dos pontos.
    """

    campos_rotas = {
        campo.name.upper(): campo.name
        for campo in arcpy.ListFields(fc_rotas)
    }

    if "FACILITYOID" not in campos_rotas:

        raise ValueError(
            "O campo FacilityOID não foi encontrado "
            "na saída das rotas."
        )

    campo_facility_oid = campos_rotas[
        "FACILITYOID"
    ]

    oids_escolhidos = set()

    with arcpy.da.SearchCursor(
        fc_rotas,
        [campo_facility_oid]
    ) as cursor:

        for (oid,) in cursor:

            if oid is not None:

                oids_escolhidos.add(
                    int(oid)
                )

    if not oids_escolhidos:

        raise RuntimeError(
            "Nenhum FacilityOID foi encontrado."
        )

    campo_oid_original = (
        arcpy.Describe(
            FC_PONTOS_LINHAS
        ).OIDFieldName
    )

    campo_oid_sql = (
        arcpy.AddFieldDelimiters(
            FC_PONTOS_LINHAS,
            campo_oid_original
        )
    )

    lista_oids = ",".join(
        str(oid)
        for oid in sorted(oids_escolhidos)
    )

    expressao = (
        f"{campo_oid_sql} IN ({lista_oids})"
    )

    nome_layer = (
        f"lyr_pontos_vencedores_{int(time.time())}"
    )

    arcpy.management.MakeFeatureLayer(
        FC_PONTOS_LINHAS,
        nome_layer
    )

    try:

        arcpy.management.SelectLayerByAttribute(
            nome_layer,
            "NEW_SELECTION",
            expressao
        )

        apagar_se_existir(
            fc_saida
        )

        arcpy.management.CopyFeatures(
            nome_layer,
            fc_saida
        )

    finally:

        try:
            arcpy.management.Delete(
                nome_layer
            )
        except Exception:
            pass

    return len(oids_escolhidos)


def contar_status(dataset):
    """
    Conta os valores do campo Status.
    """

    campos = {
        campo.name.upper(): campo.name
        for campo in arcpy.ListFields(dataset)
    }

    if "STATUS" not in campos:
        return {}

    campo_status = campos["STATUS"]

    resultado = {}

    with arcpy.da.SearchCursor(
        dataset,
        [campo_status]
    ) as cursor:

        for (status,) in cursor:

            resultado[status] = (
                resultado.get(status, 0) + 1
            )

    return resultado


# =====================================================================
# PROCESSAMENTO PRINCIPAL
# =====================================================================

def executar():

    licenca_retirada = False
    camada_rede = None
    centroides_temporarios = None

    log_bloco(
        "CLOSEST FACILITY — MENOR ROTA POR MUNICÍPIO"
    )

    try:

        # -------------------------------------------------------------
        # MOSTRAR OS INPUTS
        # -------------------------------------------------------------

        log_bloco(
            "INPUTS UTILIZADOS"
        )

        log(
            f"Network Dataset: {NETWORK_DATASET}"
        )

        log(
            f"Pontos candidatos: {FC_PONTOS_LINHAS}"
        )

        log(
            f"Centroides: {FC_CENTROIDES}"
        )

        log(
            f"Campo municipal: {CAMPO_ID_MUNICIPIO}"
        )

        log(
            f"GDB de saída: {GDB_SAIDA}"
        )

        log(
            f"Modo de viagem: {NOME_MODO_VIAGEM}"
        )

        # -------------------------------------------------------------
        # VALIDAR INPUTS
        # -------------------------------------------------------------

        log_bloco(
            "VALIDANDO OS INPUTS"
        )

        validar_dataset(
            NETWORK_DATASET,
            "Network Dataset"
        )

        validar_dataset(
            FC_PONTOS_LINHAS,
            "Camada de pontos candidatos"
        )

        validar_dataset(
            FC_CENTROIDES,
            "Camada de centroides"
        )

        validar_dataset(
            GDB_SAIDA,
            "Geodatabase de saída"
        )

        validar_tipo_geometria(
            FC_PONTOS_LINHAS,
            "POINT"
        )

        validar_tipo_geometria(
            FC_CENTROIDES,
            "POINT"
        )

        localizar_campo(
            FC_CENTROIDES,
            CAMPO_ID_MUNICIPIO
        )

        total_pontos = int(
            arcpy.management.GetCount(
                FC_PONTOS_LINHAS
            )[0]
        )

        total_centroides = int(
            arcpy.management.GetCount(
                FC_CENTROIDES
            )[0]
        )

        if total_pontos == 0:

            raise ValueError(
                "A camada de pontos candidatos está vazia."
            )

        if total_centroides == 0:

            raise ValueError(
                "A camada de centroides está vazia."
            )

        log(
            f"Pontos candidatos encontrados: "
            f"{total_pontos:,}"
        )

        log(
            f"Centroides encontrados: "
            f"{total_centroides:,}"
        )

        # -------------------------------------------------------------
        # SISTEMAS DE COORDENADAS
        # -------------------------------------------------------------

        log_bloco(
            "SISTEMAS DE COORDENADAS"
        )

        sr_rede = (
            arcpy.Describe(
                NETWORK_DATASET
            ).spatialReference
        )

        sr_pontos = (
            arcpy.Describe(
                FC_PONTOS_LINHAS
            ).spatialReference
        )

        sr_centroides = (
            arcpy.Describe(
                FC_CENTROIDES
            ).spatialReference
        )

        log(
            f"Rede: {sr_rede.name} | "
            f"WKID: {sr_rede.factoryCode}"
        )

        log(
            f"Pontos: {sr_pontos.name} | "
            f"WKID: {sr_pontos.factoryCode}"
        )

        log(
            f"Centroides: {sr_centroides.name} | "
            f"WKID: {sr_centroides.factoryCode}"
        )

        if (
            sr_rede.factoryCode
            != sr_pontos.factoryCode
            or
            sr_rede.factoryCode
            != sr_centroides.factoryCode
        ):

            log(
                "Os sistemas de coordenadas não são iguais.",
                nivel="AVISO"
            )

        else:

            log(
                "Network Dataset, pontos e centroides "
                "possuem o mesmo WKID."
            )

        # -------------------------------------------------------------
        # LICENÇA
        # -------------------------------------------------------------

        log_bloco(
            "LICENÇA NETWORK ANALYST"
        )

        status_licenca = arcpy.CheckExtension(
            "network"
        )

        log(
            f"Status da licença: {status_licenca}"
        )

        if status_licenca == "Available":

            arcpy.CheckOutExtension(
                "network"
            )

            licenca_retirada = True

            log(
                "Licença Network Analyst ativada."
            )

        elif status_licenca == "CheckedOut":

            log(
                "A licença já estava ativada."
            )

        else:

            raise RuntimeError(
                "A licença Network Analyst não está disponível.\n"
                f"Status: {status_licenca}"
            )

        # -------------------------------------------------------------
        # NETWORK DATASET LAYER
        # -------------------------------------------------------------

        log_bloco(
            "ABRINDO O NETWORK DATASET"
        )

        with acompanhar_etapa(
            "Criar layer temporária do Network Dataset"
        ):

            camada_rede = (
                criar_layer_network_dataset()
            )

        # -------------------------------------------------------------
        # MODO DE VIAGEM
        # -------------------------------------------------------------

        nome_modo_real, modo_viagem = (
            obter_modo_viagem(
                camada_rede
            )
        )

        log(
            f"Modo de viagem encontrado: "
            f"{nome_modo_real}"
        )

        # -------------------------------------------------------------
        # CENTROIDES TEMPORÁRIOS
        # -------------------------------------------------------------

        log_bloco(
            "PREPARANDO OS CENTROIDES"
        )

        with acompanhar_etapa(
            "Criar cópia temporária dos centroides"
        ):

            (
                centroides_temporarios,
                campo_id_centroides
            ) = preparar_centroides_temporarios()

        # -------------------------------------------------------------
        # CALCULAR LOCALIZAÇÕES DOS PONTOS
        # -------------------------------------------------------------

        log_bloco(
            "LOCALIZAÇÃO DOS PONTOS CANDIDATOS NA REDE"
        )

        campos_pontos_existentes = (
            possui_campos_localizacao(
                FC_PONTOS_LINHAS
            )
        )

        if PRECALCULAR_PONTOS:

            if (
                campos_pontos_existentes
                and
                not RECALCULAR_PONTOS
            ):

                log(
                    "Os campos de localização já existem. "
                    "Eles serão reutilizados."
                )

            else:

                with acompanhar_etapa(
                    "Calculate Locations dos pontos candidatos"
                ):

                    calcular_localizacoes(
                        FC_PONTOS_LINHAS,
                        camada_rede,
                        TOLERANCIA_PONTOS,
                        modo_viagem
                    )

        else:

            log(
                "O pré-cálculo dos pontos está desativado. "
                "O solver localizará os pontos durante a análise.",
                nivel="AVISO"
            )

        imprimir_localizacoes(
            FC_PONTOS_LINHAS,
            "Pontos candidatos"
        )

        # -------------------------------------------------------------
        # CALCULAR LOCALIZAÇÕES DOS CENTROIDES
        # -------------------------------------------------------------

        log_bloco(
            "LOCALIZAÇÃO DOS CENTROIDES NA REDE"
        )

        with acompanhar_etapa(
            "Calculate Locations dos centroides"
        ):

            calcular_localizacoes(
                centroides_temporarios,
                camada_rede,
                TOLERANCIA_CENTROIDES,
                modo_viagem
            )

        imprimir_localizacoes(
            centroides_temporarios,
            "Centroides"
        )

        # -------------------------------------------------------------
        # CONFIGURAR O SOLVER
        # -------------------------------------------------------------

        log_bloco(
            "CONFIGURANDO O CLOSEST FACILITY"
        )

        solver = arcpy.nax.ClosestFacility(
            camada_rede
        )

        solver.travelMode = modo_viagem

        # Centroide -> ponto candidato
        solver.travelDirection = (
            arcpy.nax.TravelDirection.ToFacility
        )

        # Somente um ponto vencedor por centroide
        solver.defaultTargetFacilityCount = 1

        # Sem distância máxima de corte
        solver.defaultImpedanceCutoff = None

        # Distância apresentada em quilômetros
        solver.distanceUnits = (
            arcpy.nax.DistanceUnits.Kilometers
        )

        # Geometria completa seguindo a rede
        solver.routeShapeType = (
            arcpy.nax.RouteShapeType
            .TrueShapeWithMeasures
        )

        # Não criar instruções de navegação
        solver.returnDirections = False

        # Ignorar entradas inválidas sem interromper tudo
        solver.ignoreInvalidLocations = True

        tipo_facilities = (
            arcpy.nax
            .ClosestFacilityInputDataType
            .Facilities
        )

        tipo_incidents = (
            arcpy.nax
            .ClosestFacilityInputDataType
            .Incidents
        )

        # Tolerâncias separadas por tipo de entrada
        try:

            solver.setLocateSettingsOverrides(
                tipo_facilities,
                allow_auto_relocate=True,
                search_tolerance=RAIO_DESTINOS_M,
                search_tolerance_units=(
                    arcpy.nax.DistanceUnits.Meters
                )
            )

            solver.setLocateSettingsOverrides(
                tipo_incidents,
                allow_auto_relocate=True,
                search_tolerance=RAIO_ORIGENS_M,
                search_tolerance_units=(
                    arcpy.nax.DistanceUnits.Meters
                )
            )

            log(
                "Tolerâncias separadas configuradas."
            )

        except Exception as erro_tolerancia:

            solver.searchTolerance = max(RAIO_DESTINOS_M, RAIO_ORIGENS_M)

            solver.searchToleranceUnits = (
                arcpy.nax.DistanceUnits.Meters
            )

            log(
                "A versão do ArcGIS não aceitou tolerâncias "
                "separadas. Foi usado o maior raio configurado.",
                nivel="AVISO"
            )

            log(
                f"Detalhe: {erro_tolerancia}",
                nivel="AVISO"
            )

        # -------------------------------------------------------------
        # CARREGAR FACILITIES
        # -------------------------------------------------------------

        log_bloco(
            "CARREGANDO OS 1,3 MILHÃO DE PONTOS"
        )

        usar_location_fields_pontos = (
            possui_campos_localizacao(
                FC_PONTOS_LINHAS
            )
        )

        mapeamento_facilities = (
            solver.fieldMappings(
                tipo_facilities,
                use_location_fields=(
                    usar_location_fields_pontos
                )
            )
        )

        log(
            "Campos de localização pré-calculados: "
            f"{usar_location_fields_pontos}"
        )

        with acompanhar_etapa(
            "Carregar Facilities no Closest Facility"
        ):

            solver.load(
                tipo_facilities,
                FC_PONTOS_LINHAS,
                mapeamento_facilities
            )

        total_facilities_carregadas = (
            solver.count(
                tipo_facilities
            )
        )

        log(
            f"Facilities carregadas: "
            f"{total_facilities_carregadas:,}"
        )

        # -------------------------------------------------------------
        # CARREGAR INCIDENTS
        # -------------------------------------------------------------

        log_bloco(
            "CARREGANDO OS CENTROIDES"
        )

        mapeamento_incidents = (
            solver.fieldMappings(
                tipo_incidents,
                use_location_fields=True
            )
        )

        if "ID" not in mapeamento_incidents:

            raise ValueError(
                "O campo ID não está disponível no "
                "mapeamento de Incidents."
            )

        mapeamento_incidents[
            "ID"
        ].mappedFieldName = campo_id_centroides

        if "Name" in mapeamento_incidents:

            mapeamento_incidents[
                "Name"
            ].mappedFieldName = campo_id_centroides

        with acompanhar_etapa(
            "Carregar Incidents no Closest Facility"
        ):

            solver.load(
                tipo_incidents,
                centroides_temporarios,
                mapeamento_incidents
            )

        total_incidents_carregados = (
            solver.count(
                tipo_incidents
            )
        )

        log(
            f"Incidents carregados: "
            f"{total_incidents_carregados:,}"
        )

        # -------------------------------------------------------------
        # EXECUTAR O SOLVE
        # -------------------------------------------------------------

        log_bloco(
            "EXECUTANDO O SOLVE"
        )

        log(
            "Para cada centroide, será procurado o ponto "
            "que produz a menor rota pela rede."
        )

        with acompanhar_etapa(
            "Solve do Closest Facility"
        ):

            resultado = solver.solve()

        imprimir_mensagens_solver(
            resultado
        )

        if not resultado.solveSucceeded:

            raise RuntimeError(
                "O Closest Facility não conseguiu "
                "concluir a análise."
            )

        log(
            "Solve concluído com sucesso."
        )

        # -------------------------------------------------------------
        # EXPORTAR AS ROTAS
        # -------------------------------------------------------------

        log_bloco(
            "EXPORTANDO AS ROTAS"
        )

        apagar_se_existir(
            FC_ROTAS
        )

        with acompanhar_etapa(
            "Exportar Feature Class de rotas"
        ):

            resultado.export(
                arcpy.nax
                .ClosestFacilityOutputDataType
                .Routes,
                FC_ROTAS
            )

        # -------------------------------------------------------------
        # EXPORTAR OS CENTROIDES COM STATUS
        # -------------------------------------------------------------

        log_bloco(
            "EXPORTANDO OS CENTROIDES COM STATUS"
        )

        apagar_se_existir(
            FC_CENTROIDES_STATUS
        )

        with acompanhar_etapa(
            "Exportar centroides com Status"
        ):

            resultado.export(
                arcpy.nax
                .ClosestFacilityOutputDataType
                .Incidents,
                FC_CENTROIDES_STATUS
            )

        # -------------------------------------------------------------
        # COPIAR OS PONTOS VENCEDORES
        # -------------------------------------------------------------

        log_bloco(
            "COPIANDO OS PONTOS ESCOLHIDOS"
        )

        with acompanhar_etapa(
            "Copiar os pontos vencedores"
        ):

            total_pontos_escolhidos = (
                copiar_pontos_escolhidos(
                    FC_ROTAS,
                    FC_PONTOS_ESCOLHIDOS
                )
            )

        # -------------------------------------------------------------
        # VALIDAÇÃO FINAL
        # -------------------------------------------------------------

        total_rotas = int(
            arcpy.management.GetCount(
                FC_ROTAS
            )[0]
        )

        total_centroides_saida = int(
            arcpy.management.GetCount(
                FC_CENTROIDES_STATUS
            )[0]
        )

        log_bloco(
            "RESULTADO FINAL"
        )

        log(
            f"Centroides de entrada: "
            f"{total_centroides:,}"
        )

        log(
            f"Centroides na saída: "
            f"{total_centroides_saida:,}"
        )

        log(
            f"Rotas criadas: "
            f"{total_rotas:,}"
        )

        log(
            f"Pontos distintos escolhidos: "
            f"{total_pontos_escolhidos:,}"
        )

        status_centroides = contar_status(
            FC_CENTROIDES_STATUS
        )

        significados = {
            0: "OK",
            1: "Não localizado",
            2: "Elemento da rede não encontrado",
            3: "Elemento não transitável",
            4: "Valor inválido",
            5: "Não alcançado",
            6: "Violação de janela de tempo",
            7: "Realocado"
        }

        if status_centroides:

            log(
                "Status dos centroides:"
            )

            for status, quantidade in sorted(
                status_centroides.items(),
                key=lambda item: (
                    item[0] is None,
                    item[0] if item[0] is not None else 999
                )
            ):

                descricao = significados.get(
                    status,
                    "Outro"
                )

                log(
                    f"Status {status}: "
                    f"{quantidade:,} — {descricao}"
                )

        log(
            f"Camada de rotas:\n{FC_ROTAS}"
        )

        log(
            f"Pontos escolhidos:\n"
            f"{FC_PONTOS_ESCOLHIDOS}"
        )

        log(
            f"Centroides com Status:\n"
            f"{FC_CENTROIDES_STATUS}"
        )

        if total_rotas == total_centroides:

            log(
                "RESULTADO: OK"
            )

            log(
                "Foi criada uma rota de menor distância "
                "para cada centroide."
            )

        else:

            diferenca = (
                total_centroides - total_rotas
            )

            log(
                "RESULTADO: ATENÇÃO",
                nivel="AVISO"
            )

            log(
                f"{diferenca:,} centroides não geraram rota.",
                nivel="AVISO"
            )

        log_bloco(
            "PROCESSAMENTO FINALIZADO"
        )

    finally:

        # -------------------------------------------------------------
        # LIMPEZA
        # -------------------------------------------------------------

        if centroides_temporarios:

            try:

                if arcpy.Exists(
                    centroides_temporarios
                ):

                    arcpy.management.Delete(
                        centroides_temporarios
                    )

                    log(
                        "Centroides temporários apagados."
                    )

            except Exception as erro:

                log(
                    f"Não foi possível apagar os centroides "
                    f"temporários: {erro}",
                    nivel="AVISO"
                )

        if camada_rede is not None:

            try:

                arcpy.management.Delete(
                    camada_rede
                )

                log(
                    "Layer temporária da rede removida."
                )

            except Exception as erro:

                log(
                    f"Não foi possível remover a layer "
                    f"temporária: {erro}",
                    nivel="AVISO"
                )

        if licenca_retirada:

            try:

                arcpy.CheckInExtension(
                    "network"
                )

                log(
                    "Licença Network Analyst devolvida."
                )

            except Exception as erro:

                log(
                    f"Não foi possível devolver a licença: "
                    f"{erro}",
                    nivel="AVISO"
                )


# =====================================================================
# EXECUTAR
# =====================================================================

try:

    executar()

except Exception:

    log_bloco(
        "ERRO NO PROCESSAMENTO"
    )

    log(
        traceback.format_exc(),
        nivel="ERRO"
    )
