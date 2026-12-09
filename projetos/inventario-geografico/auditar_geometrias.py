# -*- coding: utf-8 -*-
import arcpy
import os

# ==============================================================================
# CONFIGURAÇÃO
# ==============================================================================
# Nome da tabela que vai guardar o histórico de todos os erros encontrados
NOME_TABELA_RELATORIO = "RELATORIO_ERROS_GERAL"

# ==============================================================================
# FUNÇÃO AUXILIAR: PREPARA O RELATÓRIO
# ==============================================================================
def garantir_tabela_relatorio(gdb):
    """Cria a tabela de relatório se ela não existir."""
    caminho_relatorio = os.path.join(gdb, NOME_TABELA_RELATORIO)
    
    if not arcpy.Exists(caminho_relatorio):
        arcpy.management.CreateTable(gdb, NOME_TABELA_RELATORIO)
        arcpy.management.AddField(caminho_relatorio, "NOME_FEATURE", "TEXT", field_length=100)
        arcpy.management.AddField(caminho_relatorio, "OID_ORIGINAL", "LONG")
        arcpy.management.AddField(caminho_relatorio, "PROBLEMA", "TEXT", field_length=100)
        arcpy.management.AddField(caminho_relatorio, "STATUS", "TEXT", field_length=50)
        print(f"   [LOG] Tabela '{NOME_TABELA_RELATORIO}' criada para auditoria.")
    
    return caminho_relatorio

# ==============================================================================
# FUNÇÃO INTELIGENTE (O Cérebro)
# ==============================================================================
def verificar_e_reparar(gdb, fc_name):
    arcpy.env.workspace = gdb
    arcpy.env.overwriteOutput = True
    
    fc_path = os.path.join(gdb, fc_name)
    tabela_temp_check = f"TEMP_CHECK_{fc_name}"
    tabela_final_relatorio = os.path.join(gdb, NOME_TABELA_RELATORIO)
    
    try:
        # 1. Diagnóstico (Sem alterar nada ainda)
        arcpy.management.CheckGeometry(fc_path, tabela_temp_check, "OGC")
        qtd_erros = int(arcpy.management.GetCount(tabela_temp_check)[0])
        
        if qtd_erros > 0:
            print(f"     🚨 {fc_name}: Encontrados {qtd_erros} erros. Registrando e Reparando...")
            
            # 2. Grava no Relatório Geral (Com o nome da Feature!)
            # Garante que a tabela existe
            garantir_tabela_relatorio(gdb)
            
            # Lê os erros temporários e joga na tabela oficial
            # Campos do CheckGeometry: FEATURE_ID, PROBLEM
            with arcpy.da.SearchCursor(tabela_temp_check, ["FEATURE_ID", "PROBLEM"]) as s_cursor:
                with arcpy.da.InsertCursor(tabela_final_relatorio, ["NOME_FEATURE", "OID_ORIGINAL", "PROBLEMA", "STATUS"]) as i_cursor:
                    for row in s_cursor:
                        oid_erro = row[0]
                        tipo_problema = row[1]
                        # Aqui inserimos o nome da feature que você pediu
                        i_cursor.insertRow((fc_name, oid_erro, tipo_problema, "REPARADO"))
            
            # 3. Reparo (A Cirurgia)
            arcpy.management.RepairGeometry(
                in_features=fc_path, 
                delete_null="DELETE_NULL", 
                validation_method="OGC"
            )
            print(f"     ✅ {fc_name} reparado com sucesso.")
            
        else:
            print(f"     ✅ {fc_name} está saudável. Nada a fazer.")
            
        # Limpa tabela temporária de check (já salvamos no relatório oficial)
        try: arcpy.management.Delete(tabela_temp_check)
        except: pass

    except Exception as e:
        print(f"     ❌ Erro ao processar {fc_name}: {e}")

# ==============================================================================
# FUNÇÃO PARA O MESTRE (Processa apenas o arquivo da vez)
# ==============================================================================
def executar(gdb, nome_entrada):
    print(f"   > [S00_REPARO] Verificando geometria de: {nome_entrada}")
    verificar_e_reparar(gdb, nome_entrada)
    return nome_entrada

# ==============================================================================
# EXECUÇÃO EM MASSA (Faxina Geral)
# ==============================================================================
def varredura_geral(gdb_alvo):
    print("="*60)
    print(f">>> INICIANDO VARREDURA E REPARO GERAL NO GDB <<<")
    print(f"Base: {gdb_alvo}")
    print("="*60)
    
    arcpy.env.workspace = gdb_alvo
    
    # Lista TODAS as features
    features = arcpy.ListFeatureClasses()
    
    # Garante que a tabela de relatório existe antes de começar
    garantir_tabela_relatorio(gdb_alvo)
    
    if not features:
        print("Nenhuma feature encontrada no GDB.")
        return

    print(f"Total de arquivos encontrados: {len(features)}\n")
    
    for fc in features:
        # Filtros para não processar o próprio relatório ou tabelas temp
        if fc == NOME_TABELA_RELATORIO or fc.startswith("TEMP_") or fc.startswith("RELATORIO_"):
            continue
            
        verificar_e_reparar(gdb_alvo, fc)

    print("\n" + "="*60)
    print("VARREDURA CONCLUÍDA.")
    print(f"Consulte a tabela '{NOME_TABELA_RELATORIO}' no GDB para ver os detalhes.")
    print("="*60)
