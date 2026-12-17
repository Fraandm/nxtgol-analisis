"""Estimaciones de disciplina ajustadas por el tamaño de la muestra arbitral."""

from pathlib import Path
import json
from functools import lru_cache
import numpy as np

PATH = Path(__file__).with_name("models") / "discipline_20261217.json"
NAMES = ("fouls", "cards")


def profile(ref):
    s = (ref or {}).get("sample") or {}
    if not isinstance(s, dict):
        return None
    try:
        n = int(s["matches"])
        v = np.array([float(s[k + "_per_match"]) for k in NAMES])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not 2 <= n <= 6 or not np.isfinite(v).all() or min(v) < 0:
        return None
    return n, v


def english_league(tournament):
    if tournament.get("id") == 17:
        return True
    country = str(tournament.get("category") or tournament.get("country")).casefold()
    name = str(tournament.get("name")).casefold().removeprefix("efl ")
    return country in {"england", "inglaterra"} and name in {
        "premier league",
        "championship",
        "league one",
        "league two",
    }


def adjust_fouls(data, x, projection):
    """Solo para ligas inglesas con muestra arbitral anterior al partido."""
    tournament = (data.get("match") or {}).get("tournament") or {}
    if not english_league(tournament):
        return
    ref = data.get("referee")
    prior = profile(ref)
    if prior is None:
        return
    adjusted = forecast(x, ref, parameters())["fouls"]
    factor = adjusted["total"] / projection["total"]["fouls"]
    for s in ("home", "away"):
        projection[s]["fouls"] *= factor
    projection["total"]["fouls"] = adjusted["total"]
    projection["over"]["fouls"] = adjusted["over"]
    projection["referee_matches"] = prior[0]


def design(x, ref):
    teams = x[:, 1:17]
    sample = profile(ref)
    n, v = sample if sample is not None else (0, np.zeros(2))
    out = []
    for i, j in enumerate((2, 4)):
        a, b = teams[:, j], teams[:, j + 6]
        avg = (a + b).mean()
        out.append(
            [
                1,
                abs(teams[0, 14] - teams[1, 14]),
                (a - b).mean(),
                (a + b).mean(),
                n / (n + 5) * (v[i] - avg),
            ]
        )
    return np.array(out)


def totals(z, model):
    return np.maximum(0.1, (z * np.asarray(model["coef"])).sum(-1))


@lru_cache(maxsize=1)
def parameters():
    return json.loads(PATH.read_bytes())


def forecast(x, ref, model):
    values = totals(design(x, ref), model)
    result = {}
    for i, name in enumerate(NAMES):
        cuts = (np.array(model["lines"][name]) - values[i]) / np.sqrt(
            max(1.0, values[i])
        )
        p = 1 - np.interp(cuts, model["residual"][name], np.linspace(0.001, 0.999, 501))
        result[name] = dict(
            total=float(values[i]),
            over=dict(zip(map(str, model["lines"][name]), p.tolist())),
        )
    return result
