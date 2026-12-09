# -*- coding: utf-8 -*-
import arcpy
import os
from datetime import datetime

# ==============================================================================
# FUNÇÃO AUXILIAR
# ==============================================================================
def _field_exists(fc, field_name):
    """Checa existência de campo (case-insensitive)."""
    wanted = field_name.upper()
    for f in arcpy.ListFields(fc):
        if f.name.upper() == wanted:
            return True
    return False


# ==============================================================================
# FUNÇÃO PRINCIPAL (PADRÃO PARA O MESTRE)
# ==============================================================================
def executar(gdb, nome_entrada):
    """
    Cria uma cópia do arquivo e preenche o campo HASH no formato:
    AAAAMMDDHHMMSSOID

    - AAAA: ano
    - MM: mês
    - DD: dia
    - HH: hora
    - MM: minuto
    - SS: segundo
    - OID: OBJECTID da feição

    IMPORTANTE: o timestamp (AAAAMMDDHHMMSS) é capturado UMA ÚNICA VEZ
    no início do script e fica fixo para todas as linhas.
    
    Retorna: O nome da nova feature class criada.
    """
    # 1. Configura ambiente
    arcpy.env.workspace = gdb
    arcpy.env.overwriteOutput = True

    # 2. Define nomes
    nome_saida = f"{nome_entrada}_HASH"
    fc_in = os.path.join(gdb, nome_entrada)
    fc_out = os.path.join(gdb, nome_saida)

    print(f"   > [XX_HASH] Input:  {nome_entrada}")
    print(f"   > [XX_HASH] Output: {nome_saida}")

    if not arcpy.Exists(fc_in):
        raise ValueError(f"Erro: O arquivo de entrada '{nome_entrada}' não existe.")

    try:
        # 3. Cria cópia
        print("     1/3. Criando cópia do arquivo...")
        arcpy.management.CopyFeatures(fc_in, fc_out)

        # 4. Garante campo HASH
        print("     2/3. Garantindo campo HASH...")
        if not _field_exists(fc_out, "HASH"):
            # Você disse que já ajustou para 40, então já deixo aqui 40.
            arcpy.management.AddField(fc_out, "HASH", "TEXT", field_length=40)

        # 5. Captura timestamp FIXO na hora que deu play
        ts_fixo = datetime.now().strftime("%Y%m%d%H%M%S")
        print(f"     3/3. Preenchendo HASH com timestamp fixo: {ts_fixo}")

        # Descobre nome do campo OID (pode ser OBJECTID, FID etc. depende do dataset)
        oid_field = arcpy.Describe(fc_out).OIDFieldName

        # Preenche HASH = TS_FIXO + OID
        with arcpy.da.UpdateCursor(fc_out, [oid_field, "HASH"]) as cur:
            for oid, _ in cur:
                novo_hash = f"{ts_fixo}{oid}"
                cur.updateRow((oid, novo_hash))

        print(f"   > Sucesso na Etapa HASH. Arquivo gerado: {nome_saida}")
        return nome_saida

    except Exception as e:
        print(f"   [ERRO FATAL] Falha na etapa HASH: {e}")
        raise


# ==============================================================================
# TESTE INDIVIDUAL
# ==============================================================================
