import math

# Limiares ilustrativos, em metros.
DIST_SCORE_MAXIMO_M = 5
DIST_SCORE_ZERO_M = 100

def dist_xy(a, b):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return math.hypot(dx, dy)


def clamp(v, vmin, vmax):
    return max(vmin, min(v, vmax))


def bbox_metricas(registros):
    xs = [r["xy_m"][0] for r in registros]
    ys = [r["xy_m"][1] for r in registros]

    largura = max(xs) - min(xs)
    altura = max(ys) - min(ys)

    return largura, altura


def diagonal_bbox(registros):
    largura, altura = bbox_metricas(registros)
    return math.hypot(largura, altura)


def calcular_distancia_acumulada(registros):
    if not registros:
        return registros

    registros[0]["dist_seg"] = 0.0
    registros[0]["dist_acum"] = 0.0

    acumulada = 0.0

    for i in range(1, len(registros)):
        d = dist_xy(registros[i - 1]["xy_m"], registros[i]["xy_m"])
        acumulada += d
        registros[i]["dist_seg"] = d
        registros[i]["dist_acum"] = acumulada

    return registros


def vetor_xy(p1, p2):
    return (p2[0] - p1[0], p2[1] - p1[1])


def norma_vetor(v):
    return math.hypot(v[0], v[1])


def normalizar_vetor(v):
    n = norma_vetor(v)

    if n <= 0:
        return (0.0, 0.0)

    return (v[0] / n, v[1] / n)


def score_proximidade(distancia):
    if distancia <= DIST_SCORE_MAXIMO_M:
        return 1.0

    if distancia >= DIST_SCORE_ZERO_M:
        return 0.0

    return 1.0 - ((distancia - DIST_SCORE_MAXIMO_M) / (DIST_SCORE_ZERO_M - DIST_SCORE_MAXIMO_M))


def score_ratio(valor, valor_max):
    if valor_max <= 0:
        return 0.0

    return clamp(valor / float(valor_max), 0.0, 1.0)


def score_distribuicao(registros):
    if len(registros) < 3:
        return 0.0

    dists = []

    for i in range(1, len(registros)):
        d = dist_xy(registros[i - 1]["xy_m"], registros[i]["xy_m"])
        if d > 0:
            dists.append(d)

    if len(dists) < 2:
        return 0.0

    media = sum(dists) / float(len(dists))

    if media <= 0:
        return 0.0

    variancia = sum((d - media) ** 2 for d in dists) / float(len(dists))
    desvio = math.sqrt(variancia)
    cv = desvio / media

    return clamp(1.0 - (cv / 2.0), 0.0, 1.0)


def score_direcao(v_candidato, v_tipico):
    """
    Score baseado no cosseno entre vetores.
    Mesmo sentido -> 1
    Perpendicular -> 0.5
    Oposto -> 0
    """
    a = normalizar_vetor(v_candidato)
    b = normalizar_vetor(v_tipico)

    if norma_vetor(a) == 0 or norma_vetor(b) == 0:
        return 0.0

    cosang = clamp(a[0] * b[0] + a[1] * b[1], -1.0, 1.0)

    return (cosang + 1.0) / 2.0


def make_spatial_key(x, y, tol):
    return (round(x / tol), round(y / tol))


def dedup_espacial_preservando_extremos(registros, tol_m):
    if tol_m is None or tol_m <= 0:
        return list(registros)

    registros = sorted(registros, key=lambda r: (r["dt"], r["rid"]))

    if not registros:
        return []

    rid_inicio = registros[0]["rid"]
    rid_fim = registros[-1]["rid"]

    out = []
    vistos = set()

    for r in registros:
        x, y = r["xy_m"]
        chave = make_spatial_key(x, y, tol_m)

        if r["rid"] == rid_inicio or r["rid"] == rid_fim:
            out.append(r)
            continue

        if chave not in vistos:
            vistos.add(chave)
            out.append(r)

    rids_out = {r["rid"] for r in out}

    if rid_inicio not in rids_out:
        for r in registros:
            if r["rid"] == rid_inicio:
                out.append(r)
                break

    if rid_fim not in rids_out:
        for r in registros:
            if r["rid"] == rid_fim:
                out.append(r)
                break

    unicos = []
    vistos_rid = set()

    for r in sorted(out, key=lambda r: (r["dt"], r["rid"])):
        if r["rid"] not in vistos_rid:
            unicos.append(r)
            vistos_rid.add(r["rid"])

    return unicos


def escolher_indices_por_distancia_alvo(registros, n_keep):
    n_total = len(registros)

    if n_total <= n_keep:
        return list(range(n_total))

    if n_keep <= 1:
        return [0]

    if n_keep == 2:
        return [0, n_total - 1]

    dist_total = registros[-1]["dist_acum"]

    if dist_total <= 0:
        idxs = {0, n_total - 1}
        n_mid = n_keep - 2

        for i in range(1, n_mid + 1):
            idx = round(i * (n_total - 1) / (n_keep - 1))
            idx = max(1, min(idx, n_total - 2))
            idxs.add(idx)

        if len(idxs) < n_keep:
            for j in range(1, n_total - 1):
                if j not in idxs:
                    idxs.add(j)
                    if len(idxs) == n_keep:
                        break

        return sorted(idxs)

    passo = dist_total / float(n_keep - 1)
    idxs = {0, n_total - 1}

    for i in range(1, n_keep - 1):
        alvo = passo * i
        melhor_idx = None
        melhor_diff = None

        for j in range(1, n_total - 1):
            diff = abs(registros[j]["dist_acum"] - alvo)

            if melhor_diff is None or diff < melhor_diff:
                melhor_diff = diff
                melhor_idx = j

        if melhor_idx is not None:
            idxs.add(melhor_idx)

    if len(idxs) < n_keep:
        for j in range(1, n_total - 1):
            if j not in idxs:
                idxs.add(j)
                if len(idxs) == n_keep:
                    break

    return sorted(idxs)


def distancia_maxima_entre_pontos(registros):
    if len(registros) < 2:
        return 0.0

    candidatos = []

    min_x = min(registros, key=lambda r: r["xy_m"][0])
    max_x = max(registros, key=lambda r: r["xy_m"][0])
    min_y = min(registros, key=lambda r: r["xy_m"][1])
    max_y = max(registros, key=lambda r: r["xy_m"][1])

    ids = set()

    for r in [min_x, max_x, min_y, max_y]:
        if r["rid"] not in ids:
            candidatos.append(r)
            ids.add(r["rid"])

    max_dist = 0.0

    for i in range(len(candidatos)):
        for j in range(i + 1, len(candidatos)):
            d = dist_xy(candidatos[i]["xy_m"], candidatos[j]["xy_m"])
            if d > max_dist:
                max_dist = d

    return max_dist
