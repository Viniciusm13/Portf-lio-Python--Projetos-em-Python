# Inventário de bases geográficas

Percorre geodatabases, identifica camadas e campos e conta valores ausentes. O relatório deve ficar fora das pastas de entrada.

## Execução

Execute python inventario.py PASTA relatorio.xlsx.

Os módulos opcionais auditar_geometrias.py e hash_geometrias.py expõem executar(gdb, nome_entrada) no ambiente ArcPy. A auditoria inclui reparo e o cálculo de hash grava um campo. Use cópias de teste.
