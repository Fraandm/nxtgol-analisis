"""Previa determinista para volúmenes de juego de clubes."""

from functools import lru_cache
import json
from pathlib import Path
import numpy as np

KEYS = ("shots", "shots_on_target", "fouls", "corners", "cards")
SIDES = ("home", "away")
MODEL = Path(__file__).with_name("models") / "volume_20261217.json"
FIELDS = (*KEYS, "goals_for", *(k + "_against" for k in KEYS), "goals_against")


def design(data):
    teams = []
    for side in SIDES:
        rows = (data.get("teams", {}).get(side) or {}).get("matches") or []
        valid = []
        for r in rows[:10]:
            try:
                values = [float(r[k]) for k in FIELDS]
            except (TypeError, ValueError, KeyError):
                continue
            if (
                not np.isfinite(values).all()
                or min(values) < 0
                or values[1] > values[0]
                or values[7] > values[6]
            ):
                continue
            valid.append((values, r.get("home")))
        if len(valid) < 5:
            return None
        a = np.array([v for v, _ in valid])
        homes = np.array(
            [1 if h is True else -1 if h is False else 0 for _, h in valid]
        )
        table = (data.get("standings") or {}).get(side) or {}
        try:
            n = float(table["matches"])
            ppg = float(table["points_per_game"])
            gd = float(table["goal_difference_per_game"])
        except (TypeError, ValueError, KeyError):
            return None
        if n < 5 or not np.isfinite([n, ppg, gd]).all():
            return None
        teams.append(
            [
                *a.mean(0),
                homes.mean(),
                (ppg - 1.35) * n / (n + 8),
                gd * n / (n + 8),
                len(a) / 10,
            ]
        )
    h, a = teams
    return np.array([[1, *h, *a], [0, *a, *h]])


@lru_cache(maxsize=1)
def parameters():
    return json.loads(MODEL.read_bytes())


def predict(x, params):
    scaled = (x - params["mean"]) / params["scale"]
    value = np.maximum(0.05, scaled @ params["weights"] + params["bias"])
    value[..., 1] = np.minimum(value[..., 0], value[..., 1])
    return value


def markets(total, params):
    # Residuos de una temporada separada del ajuste. Cada línea se evalúa
    # sobre la misma distribución para mantener el orden de las probabilidades.
    result = {}
    for i, key in enumerate(KEYS):
        residual = np.array(params["residuals"][key])
        s = max(1.0, total[i]) ** 0.5
        cut = (np.asarray(params["lines"][key]) - total[i]) / s
        prob = 1 - np.interp(cut, residual, np.linspace(0.001, 0.999, len(residual)))
        result[key] = dict(zip(map(str, params["lines"][key]), prob.tolist()))
    return result


def forecast(data):
    x = design(data)
    if x is None:
        return local_totals(data)
    p = parameters()
    values = predict(x, p)
    total = values.sum(0)
    result = dict(
        home=dict(zip(KEYS, values[0].tolist())),
        away=dict(zip(KEYS, values[1].tolist())),
        total=dict(zip(KEYS, total.tolist())),
        over=markets(total, p),
    )
    from . import discipline

    discipline.adjust_fouls(data, x, result)
    return result


LOCAL_MODEL = MODEL.with_name("local_totals_20261217.npz")


@lru_cache(maxsize=1)
def local_params():
    with np.load(LOCAL_MODEL, allow_pickle=False) as weights:
        return dict(weights)


def local_totals(data):
    """Totales sin desglosar cuando la previa completa carece de datos."""
    base = np.array([[14, 5, 12, 6, 1.5], [11, 4, 13, 5, 1.1]])
    form = []
    keys = KEYS[:4]
    for side in SIDES:
        history = []
        for row in ((data.get("teams") or {}).get(side) or {}).get("matches", [])[:10]:
            if not isinstance(row.get("home"), bool):
                continue
            try:
                values = np.array(
                    [
                        [float(row[k + suffix]) for k in keys] + [float(row[goal])]
                        for suffix, goal in (
                            ("", "goals_for"),
                            ("_against", "goals_against"),
                        )
                    ]
                )
            except (KeyError, TypeError, ValueError):
                continue
            if (
                not np.isfinite(values).all()
                or values.min() < 0
                or (values[:, 1] > values[:, 0]).any()
                or values[:, 0].sum() == 0
            ):
                continue
            history.append((values - (base if row["home"] else base[::-1])).ravel())
        if len(history) < 5:
            return None
        form.append(np.mean(history, axis=0))
    form = np.stack(form)
    x = np.column_stack((form[:, :5], form[::-1, 5:]))
    w = local_params()
    z = (x - w["mu"]) / w["sd"]
    total = np.r_[1, z.sum(0)] @ w["beta"]
    if total.min() < 0 or total[1] > total[0]:
        return None
    over = {}
    for i, key in enumerate(keys):
        residual = w["errors"][:, i]
        lines = w["lines"][i]
        prob = 1 - np.searchsorted(residual, lines - total[i]) / len(residual)
        over[key] = dict(zip(map(str, lines), prob.tolist()))
    return dict(totals_only=True, total=dict(zip(keys, total.tolist())), over=over)
