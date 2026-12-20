"""Experimental 1X2 ensemble. Runtime requires only NumPy and exported numeric data."""
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from .normalize import lineup_starters
from .relative_strength import match_day as day, relative_strength

MODEL = Path(__file__).with_name("models") / "ensemble.json"
SIDES = ("home", "away")
LABELS = ("home", "draw", "away")
NAMES = ("Neuronal", "CatBoost", "Poisson", "Elo", "Bayes")


def strength_features(histories, today, ratings, names):
    residuals = [relative_strength(rows, today, ratings, ratings.get(name), target_home=home)
                 for rows, name, home in zip(histories, names, (True, False))]
    return [*residuals, residuals[0] - residuals[1]]


def contrasts(x):
    """Signed home-minus-away indicators; the intercept learns venue advantage."""
    diff = x[:, :9] - x[:, 9:18]
    return np.column_stack((diff[:, 0] - diff[:, 1], (diff[:, 2] - diff[:, 3])/10,
                            diff[:, 4]/100, diff[:, 5]/7, x[:, 18]/100,
                            x[:, 19], x[:, 21] - x[:, 20], x[:, 27]))


def model_names(model):
    return NAMES + ("Fuerza relativa",) if "linear" in model else NAMES


def form(rows, today, elo):
    prior = sorted(((day(r.get("date")), r) for r in rows
                    if all(isinstance(r.get(k), (float, int)) for k in ("goals_for", "goals_against"))
                    and 0 < day(r.get("date")) < today), key=lambda x: -x[0])[:10]
    n = len(prior)
    def rate(key, default):
        values = [r[key] for _, r in prior if isinstance(r.get(key), (int, float))]
        return (sum(values)+4*default)/(len(values)+4)
    return [rate("goals_for", 1.32), rate("goals_against", 1.32),
            rate("shots", 12), rate("shots_against", 12),
            sum(elo.get(r.get("opponent"), 0) for _, r in prior)/(n+3),
            min(today-prior[0][0], 14) if n else 7,
            sum(today-d <= 14 for d, r in prior),
            sum(today-d <= 14 and r.get("home") is False for d, r in prior),
            n]


def features(home, away, gap, lineup, stage):
    return [*home, *away, gap, *lineup, *stage]


def lineup_features(h, a):
    x, y = h.get("market_value"), a.get("market_value")
    if not x or not y or min(h.get("starters") or 0, a.get("starters") or 0) < 10:
        return [0., 0., 0.]
    return [math.log(x/y), (h.get("missing_market_value") or 0)/x,
            (a.get("missing_market_value") or 0)/y]


def players(data, side):
    active = lineup_starters(data, side)
    out = ((data or {}).get(side) or {}).get("missing_players") or []
    def worth(p):
        return max(0, float(p.get("market_value") or 0))
    return dict(starters=len(active), market_value=sum(map(worth, active)),
                missing_market_value=sum(map(worth, out)),
                players=[dict(name=p.get("name"), missing=missing, value=worth(p))
                         for group, missing in [(active, False), (out, True)] for p in group])


def softmax(z):
    e = np.exp(z-z.max(axis=-1, keepdims=True))
    return e/e.sum(axis=-1, keepdims=True)


def components(x, model):
    x = np.atleast_2d(x)
    w, b = model["nn"]
    z = (x-model["mean"])/model["std"]
    for i, (weight, intercept) in enumerate(zip(w, b)):
        z = z @ weight + intercept
        if i < len(w)-1:
            z = np.maximum(0, z)
    cat = np.zeros_like(z)
    for tree in model["trees"]:
        index = np.zeros(len(x), dtype=int)
        for bit, (col, border) in enumerate(tree["tests"]):
            index += (x[:, col].astype(np.float32) > border).astype(int) << bit
        cat += np.asarray(tree["leaves"])[index]
    a, b = x[:, 0]+x[:, 10], x[:, 9]+x[:, 1]
    def poisson(rate):
        return np.exp(-rate[:, None])*rate[:, None]**np.arange(14)/np.array(
            [math.factorial(i) for i in range(14)])
    h, v = poisson(.555*a), poisson(.445*b)
    draw = (h*v).sum(axis=1)
    win = (h*(v.cumsum(axis=1)-v)).sum(axis=1)
    pois = np.stack([win, draw, 1-win-draw], axis=1)
    strength = 10**((x[:, 18]+55)/400)
    elo = np.stack([strength, .68*np.sqrt(strength), np.ones_like(win)], axis=1)
    # Gaussian naive Bayes, independent class-conditional likelihoods.
    mu, var, prior = map(np.asarray, model["bayes"])
    likelihood = -.5*(np.log(var)+(x[:, None, :]-mu)**2/var)
    bayes = softmax(np.log(prior)+likelihood.sum(axis=2)/4)
    forecasts = [softmax(z), softmax(cat), pois, elo/elo.sum(axis=1)[:, None], bayes]
    if "linear" in model:
        coefficients, intercept = model["linear"]
        forecasts.append(softmax(contrasts(x) @ np.asarray(coefficients).T + intercept))
    return np.stack(forecasts, axis=1)


def blend(raw, model, league):
    local = model["leagues"].get(str(league), model["global"])
    p = np.asarray(local["weights"]) @ raw
    p *= local["correction"]
    return p/p.sum()


def combine(raw, x, leagues, model):
    """Shared path for training, live inference and counterfactuals."""
    if not len(raw):
        return np.empty((0, 3))
    if "adaptive" not in model:
        return np.array([blend(r, model, league) for r, league in zip(raw, leagues)])
    from . import adaptive, probability_calibration
    p = adaptive.predict(raw, x, leagues, model)
    # Keep the same competition-specific base rates as the static specialists.
    corrections = np.array([model["leagues"].get(str(league), model["global"])["correction"]
                            for league in leagues])
    p *= corrections
    p /= p.sum(axis=1, keepdims=True)
    if "calibrator" in model:
        weight = model["calibration_weight"]
        p = (1-weight)*p + weight*probability_calibration.predict(p, model["calibrator"])
    return p


@lru_cache(maxsize=2)
def _read(mtime):
    return json.loads(MODEL.read_bytes())


def sensitivity(vector, model, league, prediction):
    """Recalcular el 1X2 sustituyendo un grupo cada vez por su referencia."""
    groups = {
        "Goles a favor y en contra": [0, 1, 9, 10],
        "Remates propios y rivales": [2, 3, 11, 12],
        "Nivel de los rivales": [4, 13],
        "Días de descanso": [5, 14],
        "Partidos y viajes en 14 días": [6, 7, 15, 16],
        "Tamaño de la muestra": [8, 17],
        "Diferencia Elo": [18],
        "Titulares y bajas": [19, 20, 21],
        "Fase y clasificación": [22, 23, 24],
    }
    if model.get("strength_v2"):
        groups["Forma ajustada por rival y localía"] = [25, 26, 27]
    trials = np.tile(np.asarray(vector, dtype=float), (len(groups), 1))
    reference = np.array(model["mean"], dtype=float).copy()
    # Igualdad de fuerza y ausencia de señales de alineación o clasificación.
    reference[18:] = 0.
    for row, indices in zip(trials, groups.values()):
        row[indices] = reference[indices]
    alternatives = combine(components(trials, model), trials, [league]*len(trials), model)
    diffs = [{"label": label, "delta": (prediction - alternative).tolist()}
             for label, alternative in zip(groups, alternatives)]
    return sorted(diffs, key=lambda r: max(map(abs, r["delta"])), reverse=True)


def forecast(analysis, summary, *, model=None):
    match = analysis.get("match") or {}
    today = day(match.get("start_timestamp") or match.get("start_time"))
    baseline = (summary.get("probabilities") or {}).get("winner") or {}
    empty = dict(winner=baseline, confidence=None, quality=0, agreement=0, models=0,
                 components={}, calibration_n=0, context={}, version="sin cobertura")
    if not today:
        return empty
    if model is None:
        if not MODEL.is_file():
            return empty
        model = _read(MODEL.stat().st_mtime_ns)
    if today <= model["until"]:
        return empty
    league = str((match.get("tournament") or {}).get("id"))
    elo = model["ratings"]
    teams = analysis.get("teams") or {}
    names = [(match.get(side+"_team") or {}).get("name") for side in SIDES]
    histories = [(teams.get(s) or {}).get("matches") or [] for s in SIDES]
    forms = [form(rows, today, elo) for rows in histories]
    if min(r[-1] for r in forms) < 3:
        return empty
    gap = elo.get(names[0], 0)-elo.get(names[1], 0)
    extra = strength_features(histories, today, elo, names) if model.get("strength_v2") else []
    sides = [players(analysis.get("lineups"), s) for s in SIDES]
    stage = importance(match, analysis.get("standings") or {})
    def predict(lineup):
        x = features(*forms, gap, lineup, stage) + extra
        raw = components(x, model)
        return raw[0], combine(raw, np.asarray([x]), [league], model)[0]
    lineup = lineup_features(*sides)
    raw, p = predict(lineup)
    impact = {}
    for i, side in enumerate(sides):
        impact[SIDES[i]] = []
        for player in side["players"]:
            delta = None
            if player["value"] and side["market_value"] and sides[1-i]["market_value"]:
                changed = dict(side)
                value = player["value"]
                if player["missing"]:
                    changed["missing_market_value"] -= value
                    changed["market_value"] += value
                else:
                    changed["market_value"] -= value
                    changed["missing_market_value"] += value
                pair = sides.copy()
                pair[i] = changed
                if changed["market_value"] and min(s["starters"] for s in sides) >= 10:
                    alt = predict(lineup_features(*pair))[1]
                    delta = float((alt-p if player["missing"] else p-alt)[2*i])
            impact[SIDES[i]].append(dict(name=player["name"], missing=player["missing"], delta=delta))
    agreement = int((raw.argmax(axis=1) == p.argmax()).sum())
    key = str(int(p.max()*10))
    hits, n = model["confidence"].get(key, [0, 0])
    quality = (.5*sum(r[-1] for r in forms)/20+.2*(league in model["leagues"])
               +.15*all(n in elo for n in names)+.15*all(s["market_value"] for s in sides))
    return dict(winner=dict(zip(LABELS, p.tolist())), confidence=hits/n if n >= 30 else None,
                quality=quality, agreement=agreement, models=len(raw), calibration_n=n,
                components=dict(zip(model_names(model), raw.tolist())), version=model["version"],
                drivers=sensitivity(features(*forms, gap, lineup, stage) + extra, model, league, p),
                context=dict(players=impact, importance=stage, elo_gap=gap,
                             rest=[r[5] for r in forms], trips_14d=[r[7] for r in forms],
                             matches_14d=[r[6] for r in forms], opponents=[r[4] for r in forms],
                             league_model=league in model["leagues"]))


def importance(match, standings):
    stage = str(match.get("round_name") or match.get("round") or "").lower()
    knockout = int(any(k in stage for k in ("final", "round of", "playoff", "eliminat")))
    def stakes(side):
        s = standings.get(side) or {}
        pos = s.get("position") or 0
        if (s.get("matches") or 0) < 20 or not pos:
            return 0
        return 1 if pos <= 4 else -1 if pos >= 16 else 0
    return [knockout, stakes("home"), stakes("away")]
