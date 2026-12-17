"""Fuerza doméstica y europea calculada por separado en los últimos diez partidos."""

from functools import lru_cache
from pathlib import Path
import json
import numpy as np

PARAMS = Path(__file__).with_name("models") / "continental_20261217.json"

MAJOR = (17, 34, 8, 35, 23)
UEFA = (7, 679, 17015)
FIELDS = (
    ("goals_for", "goals_against", 1),
    ("shots", "shots_against", 5),
    ("shots_on_target", "shots_on_target_against", 2),
    ("corners", "corners_against", 3),
    ("fouls", "fouls_against", 4),
)


def profile(rows):
    def signals(batch):
        result = []
        for k, against, scale in FIELDS:
            pairs = [(r.get(k), r.get(against)) for r in batch]
            valid = [
                (a, b)
                for a, b in pairs
                if all(
                    isinstance(v, (float, int)) and np.isfinite(v) and v >= 0
                    for v in (a, b)
                )
            ]
            result.extend(
                [
                    sum(a - b for a, b in valid) / (scale * (len(valid) + 4)),
                    sum(a + b for a, b in valid) / (scale * (len(valid) + 4)),
                ]
            )
        return result

    europe = [r for r in rows if r.get("tournament_id") in UEFA]
    domestic = [r for r in rows if r.get("tournament_id") not in UEFA]
    major = [r["tournament_id"] for r in domestic if r.get("tournament_id") in MAJOR]
    return np.array(
        [
            float(bool(major)),
            *[float(i in major) for i in MAJOR],
            len(domestic) / 10,
            len(europe) / 10,
            *signals(domestic),
            *signals(europe),
        ]
    )


def design(data):
    t = data["match"]["tournament"]["id"]
    h, a = [profile(data["teams"][s]["matches"][:10]) for s in ("home", "away")]
    diff = h - a
    total = h + a
    win = np.r_[1, diff, float(t == 7), float(t == 679)]
    draw = np.r_[1, abs(diff[0]), abs(diff[8]), abs(diff[18]), total[9], total[19]]
    x = np.zeros((3, len(win) + len(draw)))
    x[0, : len(win)] = win
    x[2] = -x[0]
    x[1, len(win) :] = draw
    return x, np.r_[1, total, abs(diff), float(t == 7), float(t == 679)]


@lru_cache(maxsize=1)
def parameters():
    return json.loads(PARAMS.read_bytes())


def forecast(data, lines):
    match = data.get("match") or {}
    t = match.get("tournament") or {}
    if (
        t.get("id") not in UEFA[1:]
        or match.get("status_type") != "notstarted"
        or data.get("actual")
    ):
        return None, None
    for side in ("home", "away"):
        rows = ((data.get("teams") or {}).get(side) or {}).get("matches") or []
        if not rows or not any(r.get("tournament_id") for r in rows[:10]):
            return None, None
    x, z = design(data)
    params = parameters()
    scores = x @ params["coef"]
    p = np.exp(scores - scores.max())
    winner = dict(zip(("home", "draw", "away"), (p / p.sum()).tolist()))
    outcome = dict(continental=True, winner=winner)
    keys = ("shots", "shots_on_target", "fouls", "corners")
    means = z @ params["beta"]
    if not np.isfinite(means).all() or means.min() < 0 or means[1] > means[0]:
        return outcome, None
    errors = np.array(params["errors"])
    over = {}
    for i, k in enumerate(keys):
        prob = 1 - np.searchsorted(errors[:, i], np.asarray(lines[k]) - means[i]) / len(
            errors
        )
        over[k] = dict(zip(map(str, lines[k]), prob.tolist()))
    return outcome, dict(
        continental=True,
        totals_only=True,
        total=dict(zip(keys, means.tolist())),
        over=over,
    )
