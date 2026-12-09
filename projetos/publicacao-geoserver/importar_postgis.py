import argparse
import subprocess

parser = argparse.ArgumentParser(description="Importa uma camada via serviço PostgreSQL do GDAL.")
parser.add_argument("arquivo")
parser.add_argument("servico", help="Nome do serviço configurado no libpq")
parser.add_argument("camada")
args = parser.parse_args()
if not args.servico.isidentifier() or not args.camada.isidentifier():
    parser.error("Use nomes de serviço e camada com letras, números e sublinhados.")
subprocess.run(["ogr2ogr", "-f", "PostgreSQL", "PG:service=" + args.servico,
                args.arquivo, "-nln", args.camada], check=True)
