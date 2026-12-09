# -*- coding: utf-8 -*-

"""
FME PythonCaller - QA de geometria com ArcPy/Esri (OGC) + log com data/hora

Fluxo:
1. Conta feições antes.
2. CheckGeometry OGC.
3. Resume erros.
4. RepairGeometry OGC se houver problemas.
5. Conta feições depois.
6. CheckGeometry OGC novamente.
7. Compara antes x depois.
8. Devolve os resultados ao FME.

IMPORTANTE:
- ALTERA a Feature Class definida em FC_ALVO.
- KEEP_NULL evita excluir registros com geometria nula.
- Tabelas do CheckGeometry são criadas em memory e apagadas ao final.
"""

import os
import fme
import fmeobjects
import time
import traceback
from datetime import datetime
from collections import Counter


# ============================================================
# CONFIGURAÇÃO
# ============================================================

FC_ALVO = os.environ["GIS_CAMADA_QA"]


VALIDATION_METHOD = "OGC"
DELETE_NULL_OPTION = "KEEP_NULL"

CHECK_ANTES = r"memory\CHECK_GEOMETRY_ANTES"
CHECK_DEPOIS = r"memory\CHECK_GEOMETRY_DEPOIS"

MAX_TEXTO = 4000


# ============================================================
# LOG DO FME
# ============================================================

FME_LOG = fmeobjects.FMELogFile()


def log(mensagem, severidade=None):
    if severidade is None:
        severidade = fmeobjects.FME_INFORM

    texto = (
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
        f"{mensagem}"
    )

    FME_LOG.logMessageString(texto, severidade)


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

def formatar_tempo(segundos):
    segundos = int(round(segundos))
    horas, resto = divmod(segundos, 3600)
    minutos, segundos = divmod(resto, 60)
    return f"{horas:02d}:{minutos:02d}:{segundos:02d}"


def limitar_texto(texto, limite=MAX_TEXTO):
    if texto is None:
        return ""

    texto = str(texto)

    if len(texto) <= limite:
        return texto

    return texto[: limite - 15] + "...[TRUNCADO]"


def apagar_se_existir(arcpy, caminho):
    try:
        if arcpy.Exists(caminho):
            arcpy.management.Delete(caminho)
    except Exception as erro:
        log(
            f"AVISO: não foi possível apagar temporário {caminho}: {erro}",
            fmeobjects.FME_WARN,
        )


def resumir_check_geometry(arcpy, tabela_check):
    qtd_problemas = int(
        arcpy.management.GetCount(tabela_check).getOutput(0)
    )

    if qtd_problemas == 0:
        return 0, "SEM ERROS"

    campos = {
        campo.name.upper(): campo.name
        for campo in arcpy.ListFields(tabela_check)
    }

    campo_problema = campos.get("PROBLEM")

    if not campo_problema:
        return (
            qtd_problemas,
            "PROBLEMAS ENCONTRADOS, MAS CAMPO PROBLEM NÃO FOI LOCALIZADO",
        )

    contador = Counter()

    with arcpy.da.SearchCursor(tabela_check, [campo_problema]) as cursor:
        for (problema,) in cursor:
            chave = "SEM_DESCRICAO" if problema in (None, "") else str(problema)
            contador[chave] += 1

    partes = [
        f"{problema}={quantidade}"
        for problema, quantidade in sorted(
            contador.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]

    return qtd_problemas, limitar_texto(" | ".join(partes))


# ============================================================
# PYTHONCALLER
# ============================================================

class FeatureProcessor(object):

    def __init__(self):
        pass

    def input(self, feature):

        inicio_total = time.perf_counter()
        arcpy = None

        resultado = {
            "FC_ALVO": FC_ALVO,
            "ARCPY_VERSION": "",
            "QTD_ANTES": None,
            "QTD_DEPOIS": None,
            "PROBLEMAS_ANTES": None,
            "PROBLEMAS_DEPOIS": None,
            "RESUMO_ANTES": "",
            "RESUMO_DEPOIS": "",
            "REPAIR_EXECUTADO": "NAO",
            "TEMPO_CHECK_ANTES": "",
            "TEMPO_REPAIR": "",
            "TEMPO_CHECK_DEPOIS": "",
            "TEMPO_TOTAL": "",
            "STATUS_GEOMETRIA": "",
            "CONTAGEM_IGUAL": "",
            "ERRO_PROCESSO": "",
        }

        try:
            log("=" * 70)
            log("INICIANDO QA DE GEOMETRIA")
            log(f"FC_ALVO: {FC_ALVO}")
            log(f"VALIDATION_METHOD: {VALIDATION_METHOD}")
            log(f"DELETE_NULL_OPTION: {DELETE_NULL_OPTION}")

            log("Carregando ArcPy...")
            import arcpy

            info = arcpy.GetInstallInfo()
            resultado["ARCPY_VERSION"] = info.get("Version", "DESCONHECIDA")
            log(f"ArcPy carregado. Versão ArcGIS Pro: {resultado['ARCPY_VERSION']}")

            arcpy.env.overwriteOutput = True

            if not arcpy.Exists(FC_ALVO):
                raise RuntimeError(
                    "Feature Class não encontrada. "
                    f"Confira FC_ALVO: {FC_ALVO}"
                )

            log("Feature Class localizada com sucesso.")

            apagar_se_existir(arcpy, CHECK_ANTES)
            apagar_se_existir(arcpy, CHECK_DEPOIS)

            # 1. CONTAGEM ANTES
            log("Contando feições ANTES...")
            resultado["QTD_ANTES"] = int(
                arcpy.management.GetCount(FC_ALVO).getOutput(0)
            )
            log(f"Quantidade ANTES: {resultado['QTD_ANTES']:,}".replace(",", "."))

            # 2. CHECK ANTES
            log(f"INICIANDO CheckGeometry ANTES (método {VALIDATION_METHOD})...")
            inicio = time.perf_counter()

            arcpy.management.CheckGeometry(
                [FC_ALVO],
                CHECK_ANTES,
                VALIDATION_METHOD,
            )

            resultado["TEMPO_CHECK_ANTES"] = formatar_tempo(
                time.perf_counter() - inicio
            )

            (
                resultado["PROBLEMAS_ANTES"],
                resultado["RESUMO_ANTES"],
            ) = resumir_check_geometry(arcpy, CHECK_ANTES)

            log(
                f"FINALIZADO CheckGeometry ANTES em "
                f"{resultado['TEMPO_CHECK_ANTES']}."
            )
            log(f"Problemas ANTES: {resultado['PROBLEMAS_ANTES']}")
            log(f"Resumo ANTES: {resultado['RESUMO_ANTES']}")

            # 3. REPAIR
            if resultado["PROBLEMAS_ANTES"] > 0:
                resultado["REPAIR_EXECUTADO"] = "SIM"

                log(
                    f"INICIANDO RepairGeometry "
                    f"(método {VALIDATION_METHOD}, {DELETE_NULL_OPTION})..."
                )

                inicio = time.perf_counter()

                arcpy.management.RepairGeometry(
                    FC_ALVO,
                    DELETE_NULL_OPTION,
                    VALIDATION_METHOD,
                )

                resultado["TEMPO_REPAIR"] = formatar_tempo(
                    time.perf_counter() - inicio
                )

                log(
                    f"FINALIZADO RepairGeometry em "
                    f"{resultado['TEMPO_REPAIR']}."
                )

                try:
                    mensagens_repair = arcpy.GetMessages()
                    if mensagens_repair:
                        log(
                            "Mensagens ArcPy do RepairGeometry:\n"
                            + limitar_texto(mensagens_repair, 4000)
                        )
                except Exception:
                    pass

            else:
                resultado["REPAIR_EXECUTADO"] = "NAO"
                resultado["TEMPO_REPAIR"] = "00:00:00"
                log(
                    "RepairGeometry NÃO executado: "
                    "o CheckGeometry ANTES retornou 0 problemas."
                )

            # 4. CONTAGEM DEPOIS
            log("Contando feições DEPOIS...")
            resultado["QTD_DEPOIS"] = int(
                arcpy.management.GetCount(FC_ALVO).getOutput(0)
            )
            log(f"Quantidade DEPOIS: {resultado['QTD_DEPOIS']:,}".replace(",", "."))

            resultado["CONTAGEM_IGUAL"] = (
                "SIM"
                if resultado["QTD_ANTES"] == resultado["QTD_DEPOIS"]
                else "NAO"
            )

            log(f"CONTAGEM_IGUAL: {resultado['CONTAGEM_IGUAL']}")

            # 5. CHECK DEPOIS
            log(f"INICIANDO CheckGeometry DEPOIS (método {VALIDATION_METHOD})...")
            inicio = time.perf_counter()

            arcpy.management.CheckGeometry(
                [FC_ALVO],
                CHECK_DEPOIS,
                VALIDATION_METHOD,
            )

            resultado["TEMPO_CHECK_DEPOIS"] = formatar_tempo(
                time.perf_counter() - inicio
            )

            (
                resultado["PROBLEMAS_DEPOIS"],
                resultado["RESUMO_DEPOIS"],
            ) = resumir_check_geometry(arcpy, CHECK_DEPOIS)

            log(
                f"FINALIZADO CheckGeometry DEPOIS em "
                f"{resultado['TEMPO_CHECK_DEPOIS']}."
            )
            log(f"Problemas DEPOIS: {resultado['PROBLEMAS_DEPOIS']}")
            log(f"Resumo DEPOIS: {resultado['RESUMO_DEPOIS']}")

            # 6. STATUS FINAL
            if resultado["CONTAGEM_IGUAL"] != "SIM":
                resultado["STATUS_GEOMETRIA"] = "ATENCAO_CONTAGEM_ALTERADA"
            elif resultado["PROBLEMAS_DEPOIS"] == 0:
                resultado["STATUS_GEOMETRIA"] = (
                    "OK_SEM_ERROS"
                    if resultado["PROBLEMAS_ANTES"] == 0
                    else "OK_REPARADO"
                )
            else:
                resultado["STATUS_GEOMETRIA"] = "ERROS_PERSISTENTES"

            log(f"STATUS_GEOMETRIA: {resultado['STATUS_GEOMETRIA']}")

        except Exception as erro:
            resultado["STATUS_GEOMETRIA"] = "FALHA_PROCESSO"

            mensagem = str(erro)

            if arcpy is not None:
                try:
                    mensagens_gp = arcpy.GetMessages()
                    if mensagens_gp:
                        mensagem += "\nARCPY:\n" + mensagens_gp
                except Exception:
                    pass

            mensagem += "\nTRACEBACK:\n" + traceback.format_exc()

            resultado["ERRO_PROCESSO"] = limitar_texto(mensagem)

            log(
                "FALHA NO PROCESSO:\n" + resultado["ERRO_PROCESSO"],
                fmeobjects.FME_ERROR,
            )

        finally:
            resultado["TEMPO_TOTAL"] = formatar_tempo(
                time.perf_counter() - inicio_total
            )

            log(f"TEMPO_TOTAL: {resultado['TEMPO_TOTAL']}")

            if arcpy is not None:
                log("Limpando tabelas temporárias do CheckGeometry...")
                apagar_se_existir(arcpy, CHECK_ANTES)
                apagar_se_existir(arcpy, CHECK_DEPOIS)
                log("Limpeza concluída.")

            for nome, valor in resultado.items():
                feature.setAttribute(nome, "" if valor is None else valor)

            log("QA DE GEOMETRIA FINALIZADO.")
            log("=" * 70)

            self.pyoutput(feature)

    def close(self):
        pass
