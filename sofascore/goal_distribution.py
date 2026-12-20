"""Probabilidades de marcador integradas sobre el mismo modelo que genera las muestras."""
from functools import lru_cache

import numpy as np
from . import native_histogram, native_masses, native_markets

TEMPO = 8.0
TARGET_CONCENTRATION = 22.0
CONVERSION_CONCENTRATION = 35.0


def poisson_attack(model):
    return model["neural"].get("attack_model") in ("basic_poisson_v1", "score_only_poisson_v1")


def beta_shapes(probability, concentration):
    p = min(0.99, max(0.01, probability))
    return max(0.2, p * concentration), max(0.2, (1 - p) * concentration)


def _quadrature(diagonal, adjacent):
    """Golub-Welsch. La primera fila de autovectores da los pesos normalizados."""
    matrix = np.diag(diagonal) + np.diag(adjacent, 1) + np.diag(adjacent, -1)
    nodes, vectors = np.linalg.eigh(matrix)
    return nodes, vectors[0] ** 2


@lru_cache(maxsize=4)
def _tempo(order, shape=TEMPO):
    # Laguerre generalizado para Gamma(shape, escala=1/shape).
    k = np.arange(order, dtype=float)
    n = k[1:]
    return _quadrature((2*k + shape) / shape, np.sqrt(n*(n + shape - 1)) / shape)


def _beta(p, concentration, order):
    # Jacobi desplazado a [0,1] con densidad proporcional a x^(a-1)(1-x)^(b-1).
    a, b = beta_shapes(p, concentration)
    k = np.arange(order, dtype=float)
    d = 2*k + a + b - 2
    diagonal = 0.5 * (1 + (a-b)*(a+b-2) / (d*(d+2)))
    n, z = k[1:], d[1:]
    adjacent = np.sqrt(n*(n+a-1)*(n+b-1)*(n+a+b-2) / (z*z-1)) / z
    return _quadrature(diagonal, adjacent)


def _conditional(block, remaining, tempo, weight, order):
    """P(goles adicionales | ritmo común), integrando ritmo propio y dos aciertos."""
    target, wt = _beta(block["shots_on_target_p"], TARGET_CONCENTRATION, order)
    conversion, wc = _beta(block["conversion"], CONVERSION_CONCENTRATION, order)
    # Dadas las tasas de acierto, dos filtros binomiales de una binomial
    # negativa conservan su dispersión y multiplican la media por ambas tasas.
    shots = block["shots"] * remaining * np.outer(tempo, tempo)
    mean = np.maximum(shots, 1e-6)[:, :, None] * np.outer(target, conversion).ravel()
    weights = weight[:, None] * np.outer(wt, wc).ravel()
    r = block["dispersion"]["shots"]
    q = mean / (r + mean)
    mass = (1 - q)**r * weights
    result = native_masses.compute(mass, q, r, weight, 0, goals=True)
    if result is not None:
        return result
    advance = native_histogram.mass_stepper(mass, q) if mass.size >= 4096 else None
    columns = []
    cumulative = 0.0
    for k in range(256):
        column = mass.sum(axis=(1, 2))
        columns.append(column)
        cumulative += weight @ column
        if cumulative >= 1 - 1e-10:
            break
        factor = (k + r) / (k + 1)
        if advance is None:
            mass *= q
            mass *= factor
        else:
            advance(factor)
    return np.column_stack(columns)


def _poisson(block, remaining):
    rate = remaining * block["shots"] * block["shots_on_target_p"] * block["conversion"]
    mass = [np.exp(-rate)]
    total = mass[0]
    while total < 1 - 1e-12 and len(mass) < 256:
        mass.append(mass[-1] * rate / len(mass))
        total += mass[-1]
    return np.asarray(mass)


def joint_scores(model, remaining, tempo_order=12, beta_order=8):
    """Filas de goles locales y columnas visitantes, antes de sumar el marcador."""
    if remaining <= 0:
        return np.ones((1, 1))
    if poisson_attack(model):
        joint = np.outer(_poisson(model["home"], remaining), _poisson(model["away"], remaining))
    else:
        tempo, weight = _tempo(tempo_order)
        home, away = (
            _conditional(model[side], remaining, tempo, weight, beta_order)
            for side in ("home", "away")
        )
        # Combinar antes de promediar conserva la dependencia entre ambos equipos.
        joint = home.T @ (weight[:, None] * away)
    return joint / joint.sum()


def markets(joint, current, lines):
    """Calcular sobre goles reales. Agrupar en 6+ solo al presentar la matriz."""
    h = np.arange(joint.shape[0])[:, None] + current["home"]
    a = np.arange(joint.shape[1])[None, :] + current["away"]
    lines = tuple(lines)
    sums = native_markets.compute(joint, current["home"], current["away"], lines)
    if sums is None:
        sums = np.array([
            *(joint[mask].sum() for mask in (h > a, h == a, h < a, h-a == 1, a-h == 1)),
            joint[(h > 0) & (a > 0)].sum(),
            joint[:, a[0] == 0].sum(), joint[h[:, 0] == 0].sum(),
            *(joint[h+a > line].sum() for line in lines),
        ])
    # Repartir las diezmilésimas restantes según el residuo de cada opción.
    raw = sums[:3] * 10000
    units = np.floor(raw).astype(int)
    units[np.argsort(units - raw)[:10000 - units.sum()]] += 1
    winner = dict(zip(("home", "draw", "away"), (units / 10000).tolist()))
    margins = {}
    for side, probability in zip(("home", "away"), sums[3:5]):
        one = min(winner[side], round(float(probability), 4))
        margins[side] = {"one": one, "two_plus": round(winner[side] - one, 4)}
    over_under = {}
    for line, probability in zip(lines, sums[8:]):
        over = round(float(probability), 4)
        over_under[str(line)] = dict(line=line, over=over, under=round(1-over, 4))
    limit = 6
    summary = native_histogram.score_summary(joint, current["home"], current["away"])
    if summary is None:
        matrix = np.zeros((limit+1, limit+1))
        np.add.at(matrix, (np.minimum(h, limit), np.minimum(a, limit)), joint)
        indices = np.argsort(-joint.ravel(), kind="stable")[:8]
    else:
        matrix, indices = summary
    scores = []
    for index in indices:
        i, j = divmod(int(index), joint.shape[1])
        home, away = int(h[i, 0]), int(a[0, j])
        scores.append(dict(score=f"{home}-{away}", home=home, away=away,
                           probability=round(float(joint[i, j]), 5)))
    return {
        "winner": winner,
        "win_margins": margins,
        "btts": round(float(sums[5]), 4),
        "clean_sheets": {
            "home": round(float(sums[6]), 4),
            "away": round(float(sums[7]), 4),
        },
        "goals": over_under,
        "scorelines": scores,
        "score_matrix": {
            "labels": [str(i) for i in range(limit)] + [f"{limit}+"],
            "max_goals": limit,
            "probabilities": matrix.round(5).tolist(),
        },
    }
