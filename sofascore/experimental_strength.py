"""Recalibración experimental 1X2. Solo antes del inicio, con tabla y forma disponibles."""
from math import isfinite
import json
from pathlib import Path
from functools import lru_cache

import numpy as np

from . import goal_distribution as gd

PARAMS = Path(__file__).with_name("models") / "experimental_strength_20261216.json"

FEATURES = ("localia", "log_fuerza", "puntos", "diferencia_goles", "forma",
            "remates", "a_puerta", "empate_base", "empate_general",
            "log_empate", "desigualdad", "volumen_goles")


def _difference(rows, field, against):
    pairs = [(r.get(field), r.get(against)) for r in rows]
    valid = [a-b for a, b in pairs if all(isinstance(x, (int, float)) and isfinite(x)
                                         and x >= 0 for x in (a, b))]
    return sum(valid)/(len(valid)+5)


def _strength(data, side):
    table = (data.get("standings") or {}).get(side) or {}
    rows = ((data.get("teams") or {}).get(side) or {}).get("matches", [])[:10]
    n, ppg, diff = (table.get(k) for k in ("matches","points_per_game","goal_difference_per_game"))
    if len(rows) < 5 or not all(isinstance(x,(float,int)) and isfinite(x) for x in (n,ppg,diff)):
        return None
    if n < 5 or not 0 <= ppg <= 3:
        return None
    # Reducir el peso de tablas cortas y de estadísticas incompletas.
    shrink = n / (n+8)
    return np.array([2*shrink*(ppg-1.35), shrink*diff,
                     _difference(rows,"goals_for","goals_against"),
                     _difference(rows,"shots","shots_against")/5,
                     _difference(rows,"shots_on_target","shots_on_target_against")/2])


def design(data, model, joint):
    match = data.get("match") or {}
    if (match.get("status_type") not in (None, "notstarted")
            or (data.get("actual") or {}).get("status") in ("live","finished")):
        return None
    h, a = (_strength(data, side) for side in ("home","away"))
    if h is None or a is None:
        return None
    p = np.array([np.tril(joint,-1).sum(), joint.trace(), np.triu(joint,1).sum()])
    logp = np.log(np.maximum(p, 1e-12))
    gap = np.clip(h-a, -3, 3)
    full = model["neural"].get("attack_model") != "basic_poisson_v1"
    # El empate tiene su propia corrección por ruta. La diferencia de fuerza
    # inclina local y visitante por igual en sentidos opuestos.
    x = np.zeros((3, len(FEATURES)))
    x[0,:7] = [1, (logp[0]-logp[2])/2, *gap]
    x[2,:7] = -x[0,:7]
    pace = sum(model[side]["goals"] for side in ("home","away"))
    x[1,7:] = [not full, full, logp[1]-(logp[0]+logp[2])/2,
               abs(gap[1]), np.clip(2.7-pace,-2,2)]
    return logp, x


def predict(logp, x, weights):
    scores = logp + x @ np.asarray(weights)
    exp = np.exp(scores - scores.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def adjusted_scores(data, model, joint, weights):
    """Conservar P(marcador | signo) y ajustar la masa de cada signo."""
    inputs = design(data, model, joint)
    if inputs is None:
        return joint
    logp, x = inputs
    adjusted = predict(logp, x, weights)
    i, j = np.indices(joint.shape)
    ratios = adjusted / np.exp(logp)
    result = joint * ratios[1-np.sign(i-j)]
    return result / result.sum()


@lru_cache(maxsize=1)
def parameters():
    record = json.loads(PARAMS.read_bytes())
    if record["features"] != list(FEATURES):
        raise ValueError("Esquema de recalibración incompatible")
    weights = np.asarray(record["weights"], dtype=float)
    if weights.shape != (len(FEATURES),) or not np.isfinite(weights).all():
        raise ValueError("Parámetros de recalibración inválidos")
    return weights


def forecast(data, model, joint, lines):
    """Pronóstico auxiliar, sin sustituir los mercados del motor principal."""
    adjusted = adjusted_scores(data, model, joint, parameters())
    if adjusted is joint:
        return None
    return gd.markets(adjusted, {"home": 0, "away": 0}, lines)
