"""Probabilidades por línea, integradas sobre el ritmo compartido del partido."""

import numpy as np
from . import goal_distribution as gd
from . import native_histogram

CORNER_POWER = 0.7
CARD_POWER = 0.8
INTENSITY = 10.0


def conditional(block, key, remaining, factors, weight, beta_order):
    """Media condicional, dispersión y pesos para integrar el ritmo propio."""
    if key in ("corners", "cards", "fouls"):
        power = {"corners": CORNER_POWER, "cards": CARD_POWER, "fouls": 1.0}[key]
        mean = block[key] * remaining * factors**power
        return np.maximum(mean, 1.0e-6), block["dispersion"][key], weight
    shots = block["shots"] * remaining
    target = block["shots_on_target_p"]
    conversion = block["conversion"]
    if key.startswith("basic_"):
        # Los goles siguen una Poisson independiente del ritmo en esta ruta.
        goals = shots * target * conversion
        intensity = shots if key == "basic_shots" else shots * target
        mean = (intensity - goals) * factors
        if key != "basic_saves":
            mean += goals
        return mean, None, weight
    mean = np.maximum(shots * factors, 1.0e-6)
    r = block["dispersion"]["shots"]
    if key == "shots":
        return mean, r, weight
    rates, w = gd._beta(target, gd.TARGET_CONCENTRATION, beta_order)
    if key == "saves":
        goals, wg = gd._beta(conversion, gd.CONVERSION_CONCENTRATION, beta_order)
        rates = np.outer(rates, 1 - goals).ravel()
        w = np.outer(w, wg).ravel()
    return mean[:, :, None] * rates, r, np.outer(weight, w)


def masses(mean, r, weights, common, limit):
    """Basta con cubrir todas las líneas y el percentil 99 conjunto."""
    if r is None:
        mass = np.exp(-mean) * weights
        ratio = mean
    else:
        ratio = mean / (mean + r)
        mass = np.exp(-r * np.log1p(mean / r)) * weights
    advance = native_histogram.mass_stepper(mass, ratio) if mass.size >= 4096 else None
    columns = []
    covered = 0.0
    for k in range(2048):
        col = mass.reshape(len(mean), -1).sum(axis=1)
        columns.append(col)
        covered += common @ col
        if k >= limit and covered >= 1 - 1e-7:
            return np.column_stack(columns)
        factor = (1 if r is None else r + k) / (k + 1)
        if advance is None:
            mass *= ratio
            mass *= factor
        else:
            advance(factor)
    raise ValueError(
        "La distribución no converge dentro del rango de eventos admitido."
    )


def quantiles(cdf, observed):
    levels = (0.1, 0.25, 0.5, 0.75, 0.9, 0.99)
    labels = ("p10", "p25", "median", "p75", "p90", "p99")
    counts = np.searchsorted(cdf, levels) + observed
    return dict(zip(labels, counts.tolist()))


def _total_cdf(joint):
    """Distribution of the sum, preserving shared tempo and row-major order."""
    result = native_histogram.total_cdf(joint)
    if result is not None:
        return result
    rows, cols = joint.shape
    totals = np.arange(rows)[:, None] + np.arange(cols)
    return np.cumsum(np.bincount(totals.ravel(), weights=joint.ravel()))


def score_quantiles(joint, current):
    result = {}
    for axis, s in ((1, "home"), (0, "away")):
        result[s] = quantiles(np.cumsum(joint.sum(axis)), current[s])
    cdf = _total_cdf(joint)
    result["total"] = quantiles(cdf, current["home"] + current["away"])
    return result


def lines(cdf, observed, thresholds):
    result = {}
    for line in thresholds:
        index = int(np.floor(line)) - observed
        under = 0.0 if index < 0 else float(cdf[index])
        under = round(min(1.0, max(0.0, under)), 4)
        result[str(line)] = dict(line=line, under=under, over=round(1 - under, 4))
    return result


def markets(model, state, thresholds, team_lines, order=24, beta_order=8):
    observed = state["stats"] if state else {"home": {}, "away": {}}
    remaining = state["remaining"] if state else 1.0
    basic = gd.poisson_attack(model)
    totals = {}
    saves = {}
    percentiles = {"home": {}, "away": {}, "total": {}}
    for key, levels in thresholds.items():
        if key == "goals":
            continue
        base = {s: observed[s].get(key, 0) for s in ("home", "away")}
        limit = int(max(levels))
        if key == "saves":
            limit = max(limit, int(max(team_lines)))
        if remaining <= 0:
            cdf = np.ones(limit + 1)
            for s, v in base.items():
                percentiles[s][key] = quantiles(cdf, v)
            if key == "saves":
                saves = {s: lines(cdf, v, team_lines) for s, v in base.items()}
        else:
            gamma = INTENSITY if key in ("cards", "fouls") else gd.TEMPO
            nodes, w = gd._tempo(order, gamma)
            factors = np.outer(nodes, nodes)
            route = (
                "basic_" + key
                if basic and key in ("shots", "shots_on_target", "saves")
                else key
            )
            parts = []
            for s, rival in (("home", "away"), ("away", "home")):
                mean, r, weights = conditional(
                    model[s], route, remaining, factors, w, beta_order
                )
                pmf = masses(mean, r, weights, w, limit)
                team = rival if key == "saves" else s
                side_cdf = np.cumsum(w @ pmf)
                percentiles[team][key] = quantiles(side_cdf, base[team])
                parts.append(pmf)
                if key == "saves":
                    # Un remate rival detenido corresponde al portero contrario.
                    saves[rival] = lines(side_cdf, base[rival], team_lines)
            # Condicionar antes de combinar ambos equipos evita tratarlos
            # como independientes cuando comparten el ritmo o la intensidad.
            joint = parts[0].T @ (w[:, None] * parts[1])
            cdf = _total_cdf(joint)
        percentiles["total"][key] = quantiles(cdf, sum(base.values()))
        totals[key] = lines(cdf, sum(base.values()), levels)
    return totals, saves, percentiles
