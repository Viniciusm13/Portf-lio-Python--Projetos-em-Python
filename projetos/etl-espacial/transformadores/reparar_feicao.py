# -*- coding: utf-8 -*-
"""
FME Workbench 2024 / ArcGIS Data Interoperability + ArcPy (testado: import 3.3.7).

OBJETIVO
- Receber, uma de cada vez, geometrias oriundas do Chopper que reprovaram
  no primeiro GeometryValidator.
- Copiar APENAS a geometria atual para uma FC temporaria no workspace 'memory'.
- Executar RepairGeometry com as regras OGC na FC temporaria.
- Devolver a geometria processada ao MESMO FMEFeature e preservar os atributos.
- Registrar o resultado em atributos novos sem interromper o lote em caso de erro.
- Apagar a FC temporaria no finally, inclusive quando ocorrer erro.

IMPORTANTE
- Nao modifica GDB/FC original; nao cria GDB nem SHP no disco.
- Nao atesta geometria valida: use GeometryValidator OGC SEM Attempt Repair
  depois deste PythonCaller. Recalcule vertice e area APOS o reparo.
- Para producao com milhares de FCs, testar antes as 12 partes desta amostra.
- Este codigo depende de arcpy e fmeobjects no Python do FME.
"""

import os
import time
import uuid

import fmeobjects


# Configuracao: a geometria que chega a este PythonCaller precisa estar no CRS informado em GIS_EPSG.
SRID_TEMPORARIO = int(os.environ["GIS_EPSG"])
TIPO_GEOMETRIA_TEMPORARIA = "POLYGON"
METODO_VALIDACAO = "OGC"
APAGAR_GEOMETRIA_NULA = "KEEP_NULL"  # nao deixa a ferramenta apagar registros


class FeatureProcessor(object):
    """Classe padrao esperada pelo PythonCaller do FME."""

    def __init__(self):
        self._total = 0
        self._processadas = 0
        self._erros = 0
        self._arcpy = None
        self._erro_importacao = ""
        self._log = fmeobjects.FMELogFile()
        try:
            import arcpy
            self._arcpy = arcpy
        except Exception as exc:
            self._erro_importacao = "Nao foi possivel importar arcpy: {}".format(exc)
            self._log.logMessageString(
                "[REPARO_OGC] " + self._erro_importacao,
                fmeobjects.FME_WARN,
            )

    def has_support_for(self, support_type: int) -> bool:
        # Mais conservador: nao usa Feature Table / Bulk Mode no PythonCaller.
        # Isso evita problemas com referencias de features e operacoes ArcPy.
        if support_type == fmeobjects.FME_SUPPORT_FEATURE_TABLE_SHIM:
            return False
        return False

    @staticmethod
    def _set_attr(feature, name, value):
        # Sem None numerico para evitar confusao na exposicao de atributos.
        if value is not None:
            feature.setAttribute(name, value)

    @staticmethod
    def _pct(valor_antes, valor_depois):
        if valor_antes is None or valor_depois is None or valor_antes <= 0:
            return None
        return abs(valor_depois - valor_antes) / valor_antes * 100.0

    def _emitir(self, feature, status, mensagem, duracao, versao,
                nvert_antes=None, nvert_depois=None,
                area_antes=None, area_depois=None,
                executado=False):
        feature.setAttribute("STATUS_REPARO", status)
        feature.setAttribute("REPARO_EXECUTADO", "SIM" if executado else "NAO")
        feature.setAttribute("ERRO_REPARO", mensagem[:1500] if mensagem else "")
        feature.setAttribute("TEMPO_REPARO_S", round(duracao, 3))
        feature.setAttribute("METODO_REPARO", "ARCPY_OGC_MEMORY")
        feature.setAttribute("VALIDACAO_OGC_FINAL", "PENDENTE")
        feature.setAttribute("ARCPY_VERSION", versao)
        self._set_attr(feature, "VERTICES_ARCPY_ANTES", nvert_antes)
        self._set_attr(feature, "VERTICES_ARCPY_DEPOIS", nvert_depois)
        self._set_attr(feature, "AREA_ARCPY_ANTES", area_antes)
        self._set_attr(feature, "AREA_ARCPY_DEPOIS", area_depois)
        self._set_attr(
            feature, "DIFERENCA_AREA_ARCPY_PCT",
            self._pct(area_antes, area_depois),
        )
        self.pyoutput(feature)

    def input(self, feature: fmeobjects.FMEFeature):
        inicio = time.perf_counter()
        self._total += 1

        arcpy = self._arcpy
        temp_fc = None
        wkb_original = None
        alterou_geometria = False
        executou_repair = False
        nvert_antes = None
        nvert_depois = None
        area_antes = None
        area_depois = None
        versao = "NAO_DISPONIVEL"
        mensagem = ""
        status = "ERRO"

        # Nunca encaminha o resultado diretamente ao Oracle neste script.
        # A decisao de aceite e do GeometryValidator OGC + validacao final.
        oid_origem = feature.getAttribute("OID_ORIGEM")
        try:
            if arcpy is None:
                raise RuntimeError(self._erro_importacao)

            info = arcpy.GetInstallInfo()
            versao = str(info.get("Version", "DESCONHECIDA"))

            # Exportacao e importacao binaria de geometria: FME -> ArcPy.
            # O WKB e somente da geometria da feature atual; nao altera origem.
            wkb_original = feature.exportGeometryToOGCWKB()
            if not wkb_original:
                raise ValueError("FME nao conseguiu exportar a geometria em OGC WKB.")
            geom_entrada = arcpy.FromWKB(bytearray(wkb_original))
            if geom_entrada is None or geom_entrada.pointCount <= 0:
                raise ValueError("A geometria recebida pelo ArcPy e nula ou vazia.")
            if str(geom_entrada.type).lower() != "polygon":
                raise ValueError("Esperado Polygon; recebido: {}".format(geom_entrada.type))

            nvert_antes = int(geom_entrada.pointCount)
            area_antes = float(geom_entrada.area)

            # Nome unico: uma unica feature por FC temporaria (menos RAM).
            nome_fc = "fme_reparo_" + uuid.uuid4().hex[:14]
            temp_fc = "memory\\" + nome_fc

            arcpy.management.CreateFeatureclass(
                out_path="memory",
                out_name=nome_fc,
                geometry_type=TIPO_GEOMETRIA_TEMPORARIA,
                spatial_reference=arcpy.SpatialReference(SRID_TEMPORARIO),
            )

            # SHAPE@ recebe um objeto de geometria ArcPy, inclusive poligonos.
            with arcpy.da.InsertCursor(temp_fc, ["SHAPE@"] ) as cursor:
                cursor.insertRow((geom_entrada,))

            # RepairGeometry altera SOMENTE a FC em 'memory', nao a original.
            arcpy.management.RepairGeometry(
                temp_fc,
                delete_null=APAGAR_GEOMETRIA_NULA,
                validation_method=METODO_VALIDACAO,
            )
            executou_repair = True

            formas = []
            with arcpy.da.SearchCursor(temp_fc, ["SHAPE@"] ) as cursor:
                for (geom_saida,) in cursor:
                    formas.append(geom_saida)

            if len(formas) != 1:
                raise RuntimeError(
                    "Esperada 1 feature na memoria, encontradas {}. ".format(len(formas))
                    + "O resultado NAO sera aplicado."
                )
            geom_reparada = formas[0]
            if geom_reparada is None or geom_reparada.pointCount <= 0:
                raise RuntimeError("O RepairGeometry retornou geometria nula ou vazia.")
            if str(geom_reparada.type).lower() != "polygon":
                raise RuntimeError("O RepairGeometry retornou geometria nao poligonal.")

            nvert_depois = int(geom_reparada.pointCount)
            area_depois = float(geom_reparada.area)
            wkb_reparado = geom_reparada.WKB
            if not wkb_reparado:
                raise RuntimeError("ArcPy nao conseguiu exportar a geometria reparada em WKB.")

            # Substitui somente a geometria no FMEFeature; preserva atributos.
            # Preserva explicitamente o sistema de coordenadas da feature.
            coordsys_original = feature.getCoordSys()
            feature.importGeometryFromOGCWKB(bytearray(wkb_reparado))
            alterou_geometria = True
            if coordsys_original:
                feature.setCoordSys(coordsys_original)

            # 'PROCESSADO' nao significa valido OGC: o proximo transformer valida.
            status = "PROCESSADO"
            self._processadas += 1
            self._log.logMessageString(
                "[REPARO_OGC] OID_ORIGEM={} | RESULTADO=PROCESSADO | "
                "vertices_arc={} -> {} | tempo={:.2f}s".format(
                    oid_origem,
                    nvert_antes,
                    nvert_depois,
                    time.perf_counter() - inicio,
                ),
                fmeobjects.FME_INFORM,
            )

        except Exception as exc:
            self._erros += 1
            mensagem = "{}: {}".format(type(exc).__name__, exc)
            # Se parte da geometria ja foi substituida, restaura a original.
            if alterou_geometria and wkb_original:
                try:
                    feature.importGeometryFromOGCWKB(bytearray(wkb_original))
                except Exception as retorno_exc:
                    mensagem += " | FALHA_RESTAURACAO: {}".format(retorno_exc)
            self._log.logMessageString(
                "[REPARO_OGC] OID_ORIGEM={} | RESULTADO=ERRO | {}".format(
                    oid_origem, mensagem[:600]
                ),
                fmeobjects.FME_WARN,
            )

        finally:
            # Sempre limpar para nao deixar temp consumindo RAM.
            if arcpy is not None and temp_fc:
                try:
                    if arcpy.Exists(temp_fc):
                        arcpy.management.Delete(temp_fc)
                except Exception as limpar_exc:
                    self._log.logMessageString(
                        "[REPARO_OGC] Aviso de limpeza da memoria: {}".format(limpar_exc),
                        fmeobjects.FME_WARN,
                    )

            self._emitir(
                feature=feature,
                status=status,
                mensagem=mensagem,
                duracao=time.perf_counter() - inicio,
                versao=versao,
                nvert_antes=nvert_antes,
                nvert_depois=nvert_depois,
                area_antes=area_antes,
                area_depois=area_depois,
                executado=executou_repair,
            )

    def close(self):
        self._log.logMessageString(
            "[REPARO_OGC] FIM | recebidas={} | processadas={} | erros={}".format(
                self._total, self._processadas, self._erros
            ),
            fmeobjects.FME_INFORM,
        )
