from statistics import median
from pontuacao import (
    calcular_distancia_acumulada, diagonal_bbox, dist_xy, score_direcao,
    score_distribuicao, score_proximidade, score_ratio, vetor_xy,
)

# Viagens de uma única linha e sentido, em coordenadas métricas artificiais.
viagens = {
    "A": [(0, 0), (100, 10), (200, 12), (300, 0)],
    "B": [(3, 2), (103, 12), (205, 10), (302, 3)],
    "C": [(0, 0), (12, 0), (45, 0)],
}
pesos = {"extremos": .35, "direcao": .20, "regularidade": .15,
         "comprimento": .15, "amplitude": .15}


def mediana_ponto(pontos):
    return tuple(map(median, zip(*pontos)))


def classificar(grupo):
    inicio = mediana_ponto([p[0] for p in grupo.values()])
    fim = mediana_ponto([p[-1] for p in grupo.values()])
    registros = {nome: calcular_distancia_acumulada([{"xy_m": pt} for pt in pts])
                 for nome, pts in grupo.items()}
    comprimento = {k: p[-1]["dist_acum"] for k, p in registros.items()}
    amplitude = {k: diagonal_bbox(p) for k, p in registros.items()}
    resultados = []
    for nome, pontos in grupo.items():
        criterios = {
            "extremos": (score_proximidade(dist_xy(pontos[0], inicio))
                         + score_proximidade(dist_xy(pontos[-1], fim))) / 2,
            "direcao": score_direcao(vetor_xy(pontos[0], pontos[-1]), vetor_xy(inicio, fim)),
            "regularidade": score_distribuicao(registros[nome]),
            "comprimento": score_ratio(comprimento[nome], max(comprimento.values())),
            "amplitude": score_ratio(amplitude[nome], max(amplitude.values())),
        }
        nota = sum(pesos[k] * v for k, v in criterios.items())
        resultados.append((nota, nome, criterios))
    return sorted(resultados, key=lambda r: (-r[0], r[1]))


if __name__ == "__main__":
    for nota, viagem, criterios in classificar(viagens):
        print(viagem, round(nota, 3), {k: round(v, 3) for k, v in criterios.items()})
