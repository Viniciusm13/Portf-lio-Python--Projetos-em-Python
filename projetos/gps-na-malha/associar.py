import argparse
import arcpy

parser = argparse.ArgumentParser(description="Associa rastros temporais de GPS à rede.")
parser.add_argument("pontos", help="Arquivo .lyrx com pontos habilitados para tempo instantâneo")
parser.add_argument("vias")
parser.add_argument("saida")
parser.add_argument("--viagem", default="viagem")
parser.add_argument("--trecho", default="trecho")
parser.add_argument("--de", default="origem")
parser.add_argument("--para", default="destino")
parser.add_argument("--raio", default="50 Meters")
args = parser.parse_args()
if arcpy.Exists(args.saida):
    parser.error("A saída já existe.")
camada = arcpy.management.MakeFeatureLayer(args.pontos, "gps_temporal").getOutput(0)
campos_rede = " ".join([args.trecho, args.de, args.para])
arcpy.gapro.SnapTracks(camada, args.vias, args.saida, args.viagem, args.raio, campos_rede)
print(f"Pontos na saída: {arcpy.management.GetCount(args.saida).getOutput(0)}")
