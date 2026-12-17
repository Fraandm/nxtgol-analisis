"""Aprendizaje de fuerza con historial corto y con continuidad entre temporadas."""

from collections import defaultdict, Counter
from datetime import date, datetime
from itertools import groupby
import json, hashlib
from pathlib import Path
import numpy as np
from training.train_blend import TEST, collect, ROOT
from training.train_experimental_strength import fit, target
from training.validate_engine_holdout import incorporate, metrics
from training.train_neural import _table_context
from sofascore.club_prior import State, features, predict
from sofascore.experimental_strength import _difference

PARAMS = Path(__file__).with_name("women_20261217.json")


def short(data):
    teams = []
    for s in ("home", "away"):
        rows = data["teams"][s]["matches"][:10]
        t = data["standings"][s]
        n = t["matches"]
        teams.append(
            np.array(
                [
                    _difference(rows, k, l) / scale
                    for k, l, scale in [
                        ("goals_for", "goals_against", 1),
                        ("shots", "shots_against", 5),
                        ("shots_on_target", "shots_on_target_against", 2),
                        ("corners", "corners_against", 3),
                    ]
                ]
                + [
                    (t["points_per_game"] - 1.35) * n / (n + 7),
                    t["goal_difference_per_game"] * n / (n + 7),
                ]
            )
        )
    gap = teams[0] - teams[1]
    x = np.zeros((3, len(gap) + 4))
    x[0, : len(gap) + 1] = [1, *gap]
    x[2] = -x[0]
    x[1, -3:] = [1, abs(gap[0] + 0.2), abs(gap[-1] + 0.2)]
    return x


def stream(code, end):
    state = State()
    history = defaultdict(list)
    table = defaultdict(Counter)
    season = None
    for year in range(2017, end + 1):
        collect((code, year))
        events = json.loads((ROOT / f"{code}_{year}.json").read_bytes())
        assert len({e["id"] for e in events}) == len(events)
        for day, b in groupby(
            sorted(events, key=lambda e: e["date"]), lambda e: e["date"][:10]
        ):
            batch = [g for g in b if not g["extra"]]
            if not batch:
                continue
            d = date.fromisoformat(day)
            now = d.year - int(code != "usa.nwsl" and d.month < 7)
            if now != season:
                table.clear()
            season = now
            state.open(season, d, {g[s][0] for g in batch for s in ("home", "away")})
            for g in batch:
                match = dict(
                    start_timestamp=datetime.fromisoformat(
                        g["date"].replace("Z", "+00:00")
                    ).timestamp(),
                    status_type="notstarted",
                    tournament=dict(id=999999),
                )
                data = dict(match=match, teams={}, standings={}, use_neural=True)
                for s in ("home", "away"):
                    team = g[s][0]
                    match[s + "_team"] = dict(name=team, id=-int(team))
                    data["teams"][s] = dict(name=team, matches=history[team][:10])
                    t = _table_context(table, team)
                    data["standings"][s] = dict(t, matches=t["matches_played"])
                h, a = [g[s][0] for s in ("home", "away")]
                z = features(state.teams[h], state.teams[a], state.level, False)
                x = short(data)
                yield g, data, (
                    x,
                    np.column_stack((x, z[:, [1, 2, 3, 4, 6, 7, 8, 9]])),
                ), target(g)
            state.close(
                d,
                [
                    dict(
                        home=g["home"][0],
                        away=g["away"][0],
                        hg=g["home"][1],
                        ag=g["away"][1],
                        price=None,
                    )
                    for g in batch
                ],
            )
            for g in batch:
                incorporate(g, history, table)


def train():
    rows = [
        (g["date"], x, y)
        for c in TEST
        for g, d, x, y in stream(c, 2024)
        if g["date"] >= "2019"
    ]
    mask = np.array([d < "2024" for d, x, y in rows])
    y = np.array([r[2] for r in rows])
    offset = np.zeros((len(y), 3))
    result = dict(n=len(y))
    for i, k in enumerate(("short", "long")):
        x = np.array([r[1][i] for r in rows])
        scores = {}
        for reg in (1, 10, 50, 200):
            w = fit(offset[mask], x[mask], y[mask], reg)
            scores[reg] = metrics(predict(x[~mask], w), y[~mask]).tolist()
        penalty = min(scores, key=lambda m: scores[m][2])
        result[k] = dict(
            penalty=penalty, dev=scores, coef=fit(offset, x, y, penalty).tolist()
        )
        print(k, len(y), penalty, scores[penalty])
    raw = json.dumps(result, indent=2) + "\n"
    PARAMS.write_text(raw, encoding="utf8")
    print(hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    train()
