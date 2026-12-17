"""Tasas de gol para partidos de clubes sin estadísticas de remates."""

from pathlib import Path
from functools import lru_cache
import json
import numpy as np
from . import regions, normalize

MODEL = Path(__file__).with_name("models") / "score_only_20261217.json"


def team(rows, table):
    observed = []
    for r in rows[:10]:
        try:
            a, b = float(r["goals_for"]), float(r["goals_against"])
        except (KeyError, ValueError, TypeError):
            continue
        if not (0 <= a <= 30 and 0 <= b <= 30):
            continue
        venue = 1 if r.get("home") is True else -1 if r.get("home") is False else 0
        observed.append([min(5, a), min(5, b), float(a > b) + 0.5 * (a == b), venue])
    if len(observed) < 5:
        return None
    vals = np.array(observed)
    mean = vals.mean(0)
    recent = vals[:4].mean(0)
    features = [
        mean[0] - 1.3,
        mean[1] - 1.3,
        mean[2] - 0.5,
        mean[3],
        recent[0] - mean[0],
        recent[1] - mean[1],
        (vals[:, 0] == 0).mean() - 0.25,
        (vals[:, 1] == 0).mean() - 0.25,
    ]
    standing = None
    try:
        n = float(table["matches"])
        pts = float(table["points_per_game"])
        gd = float(table["goal_difference_per_game"])
        if 1 <= n <= 100 and 0 <= pts <= 3 and abs(gd) <= 10:
            w = n / (n + 9)
            standing = [(pts - 1.35) * w, gd * w, w - 0.6]
    except (KeyError, ValueError, TypeError):
        pass
    return features, standing


def design(data):
    both = []
    for s in ("home", "away"):
        rows = ((data.get("teams") or {}).get(s) or {}).get("matches") or []
        info = team(rows, (data.get("standings") or {}).get(s) or {})
        if info is None:
            return None
        both.append(info)
    vectors = [v[0] for v in both]
    table = all(v[1] is not None for v in both)
    if table:
        for i, v in enumerate(both):
            vectors[i].extend(v[1])
    h, a = vectors
    return np.array([[1, 1, *h, *a], [1, 0, *a, *h]], dtype=float)


def eligible(data):
    match = data.get("match") or {}
    if regions.is_national_match(match) or normalize.lineup_status(
        data.get("lineups")
    ) in ("probable", "confirmada"):
        return False
    if data.get("use_neural") is False:
        return False
    for s in ("home", "away"):
        rows = ((data.get("teams") or {}).get(s) or {}).get("matches") or []
        for r in rows[:10]:
            if any(
                r.get(k) is not None
                for k in (
                    "shots",
                    "shots_against",
                    "shots_on_target",
                    "shots_on_target_against",
                    "xg_for",
                    "xg_against",
                )
            ):
                return False
    return True


@lru_cache(maxsize=1)
def parameters():
    return json.loads(MODEL.read_bytes())


def rates(x, params):
    key = "table" if x.shape[-1] == 24 else "form"
    return np.exp(np.clip(x @ np.array(params[key]["coef"]), -1.6, 1.55))


AUX = MODEL.with_name("score_counts_20261217.json")


@lru_cache(maxsize=1)
def count_parameters():
    return json.loads(AUX.read_bytes())


def apply(data, model, card_mean):
    if not eligible(data):
        return False
    x = design(data)
    if x is None:
        return False
    goals = rates(x, parameters())
    key = "table" if x.shape[-1] == 24 else "form"
    counts = np.exp(np.clip(x @ np.array(count_parameters()[key]["coef"]), -3, 4))
    has_cards = any(
        r.get("cards") is not None or r.get("cards_against") is not None
        for side in ("home", "away")
        for r in data["teams"][side]["matches"][:10]
    )
    for s, goal, count in zip(("home", "away"), goals, counts):
        saved, off, _, _, cards = map(float, count)
        targets = float(goal) + saved
        b = model[s]
        b.update(
            goals=float(goal),
            shots=targets + off,
            shots_on_target_p=targets / (targets + off),
            conversion=float(goal) / targets,
            expected_shots_on_target=targets,
        )
        if not has_cards:
            b["cards"] = cards / card_mean
    model["neural"].update(
        attack_model="score_only_poisson_v1",
        input=key,
        retained_metrics=["corners", "fouls"] + (["cards"] if has_cards else []),
    )
    model["warnings"].append(
        "Sin remates históricos. Los goles se estiman con marcadores previos. Las demás estadísticas son aproximaciones."
    )
    return True
