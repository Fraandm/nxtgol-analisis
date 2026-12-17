"""Paradas registradas directamente, separadas del marcador simulado."""

from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from . import volume

MODEL = Path(__file__).with_name("models") / "keeper_20261217.json"


def design(data):
    x = volume.design(data)
    if x is None:
        return None
    features = []
    for s in volume.SIDES:
        rows = data["teams"][s]["matches"][:10]
        observations = []
        for r in rows:
            try:
                vals = [
                    float(r[k])
                    for k in (
                        "saves",
                        "saves_against",
                        "shots_on_target_against",
                        "shots_on_target",
                    )
                ]
            except (KeyError, TypeError, ValueError):
                continue
            if not np.isfinite(vals).all() or min(vals) < 0:
                continue
            observations.append(vals)
        if len(observations) < 5:
            return None
        a = np.array(observations)
        rates = (a[:, :2].sum(0) + 7) / (a[:, 2:].sum(0) + 10)
        features.append([*a[:, :2].mean(0), *rates])
    h, a = features
    return np.column_stack((x, np.array([[*h, *a], [*a, *h]])))


@lru_cache(maxsize=1)
def parameters():
    return json.loads(MODEL.read_bytes())


def estimate(x, model):
    return np.maximum(
        0.05, ((x - model["mean"]) / model["scale"]) @ model["weights"] + model["bias"]
    )


def forecast(data, model=None):
    x = design(data)
    if x is None:
        return None
    p = parameters() if model is None else model
    values = estimate(x, p)[:, 0]
    result = {}
    for s, v in zip(("home", "away", "total"), [*values, values.sum()]):
        family = "total" if s == "total" else "team"
        r = p["residual"][family]
        lines = p["lines"][family]
        cut = (np.asarray(lines) - v) / np.sqrt(max(1.0, v))
        prob = 1 - np.interp(cut, r, np.linspace(0.001, 0.999, len(r)))
        result[s] = dict(mean=float(v), over=dict(zip(map(str, lines), prob.tolist())))
    return result
