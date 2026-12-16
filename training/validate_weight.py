"""Comparación temporal del peso GBM. Ejecutar con python -m training.validate_weight DIR."""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np

from sofascore import neural, simulation
from training.train_neural import _table_context, DATA_PATHS

LEAGUES = {"E0": 17, "SP1": 8, "I1": 23, "D1": 35, "F1": 34}
START, END = "2026-11-16", "2026-12-14"
SIDES = ("home", "away")


def fixtures(path):
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if not row["Date"]:
                continue
            day = datetime.strptime(row["Date"], "%d/%m/%Y").date().isoformat()
            if day <= END:
                yield day, row


def team_ids(records, games, league):
    # Identificar equipos solo por encuentros anteriores a la reserva.
    index = defaultdict(list)
    for r in records:
        if r["tournament_id"] == league:
            index[r["date"][:10], r["home_score"], r["away_score"]].append(r)
    votes = defaultdict(Counter)
    for day, row in games:
        if day >= START:
            continue
        hits = index[day, int(row["FTHG"]), int(row["FTAG"])]
        if len(hits) == 1:
            for side in SIDES:
                votes[row[side.title()+"Team"]][hits[0][side+"_team_id"]] += 1
    ids = {}
    for name, candidates in votes.items():
        winner, count = candidates.most_common(1)[0]
        if count < 2 or count * 2 <= sum(candidates.values()):
            raise ValueError((name, candidates))
        ids[name] = winner
    if len(set(ids.values())) != len(ids):
        raise ValueError("Identificadores duplicados")
    return ids


def stats(row, prefix):
    def number(key):
        return float(row[prefix + key])
    return dict(shots=number("S"), shots_on_target=number("ST"),
                fouls=number("F"), corners=number("C"), cards=number("Y")+number("R"),
                xg=number("xG") if row.get(prefix+"xG") else None)


def replay(games, ids, league, *, freeze_day=True, start=START):
    history = defaultdict(list)
    table = defaultdict(Counter)
    previous_day = None
    for day, row in games:
        if day != previous_day:
            # Ningún desenlace del mismo día puede influir en la clasificación.
            opening_table = {name: stats.copy() for name, stats in table.items()}
            previous_day = day
        names = [row["HomeTeam"], row["AwayTeam"]]
        goals = [int(row["FTHG"]), int(row["FTAG"])]
        stamp = datetime.fromisoformat(day+"T"+row["Time"]).replace(tzinfo=timezone.utc)
        if day >= start:
            match = {"start_timestamp": stamp.timestamp(), "tournament": {"id": league}}
            analysis = dict(match=match, teams={}, standings={}, use_neural=True)
            for side, name in zip(SIDES, names):
                match[side+"_team"] = dict(id=ids[name], name=name)
                rows = history[name][:10]
                if not rows or rows[0]["date"] >= day:
                    raise ValueError(name)
                analysis["teams"][side] = dict(matches=rows, name=name)
                standing = _table_context(opening_table if freeze_day else table, name)
                standing["matches"] = standing["matches_played"]
                analysis["standings"][side] = standing
            yield day, analysis, np.array(goals)
        # Incorporar el resultado únicamente después de pronosticar.
        if row.get("result_only"):
            continue
        values = [stats(row, p) for p in "HA"]
        for i, name in enumerate(names):
            own, other = goals[i], goals[1-i]
            table[name].update(matches=1, goals_for=own, goals_against=other,
                               points=3 if own > other else int(own == other))
            data = dict(home=i == 0, date=day, start_time=stamp.isoformat(),
                        goals_for=own, goals_against=other, stats_available=True)
            for key, value in values[i].items():
                data["xg_for" if key == "xg" else key] = value
                data[key+"_against"] = values[1-i][key]
            history[name].insert(0, data)


def forecast(model, analysis, seed):
    with patch.object(neural, "_load_model", return_value=model):
        result = simulation.run_simulation(analysis, iterations=50000, seed=seed)
    if not result.model["neural"]["applied"]:
        raise ValueError("Modelo inactivo")
    expected = []
    for side in SIDES:
        block = result.model[side]
        expected.append(block["shots"] * block["shots_on_target_p"] * block["conversion"])
    diff = result.samples["home_goals"] - result.samples["away_goals"]
    probs = np.array([(diff > 0).mean(), (diff == 0).mean(), (diff < 0).mean()])
    return np.asarray(expected), probs


def score(model, analysis, actual, seed):
    expected, probs = forecast(model, analysis, seed)
    winner = 1 - int(np.sign(actual[0] - actual[1]))
    return [np.abs(actual - expected).mean(), np.sum((probs - np.eye(3)[winner])**2),
            -np.log(max(probs[winner], 1e-12))]


def summary(rows):
    scores = np.array([r[2] for r in rows])
    delta = scores[:, 1] - scores[:, 0]
    # Remuestreo pareado de jornadas por liga y semana.
    blocks = defaultdict(list)
    for i, (league, day, _) in enumerate(rows):
        blocks[league, datetime.fromisoformat(day).isocalendar()[1]].append(i)
    sums = np.array([delta[idx].sum(axis=0) for idx in blocks.values()])
    sizes = np.array([len(idx) for idx in blocks.values()])
    ids = np.random.default_rng(1512).integers(len(blocks), size=(10000, len(blocks)))
    samples = sums[ids].sum(axis=1) / sizes[ids].sum(axis=1)[:, None]
    return dict(matches=len(rows), blocks=len(blocks), mean=scores.mean(axis=0).tolist(),
                delta=delta.mean(axis=0).tolist(),
                interval95=np.quantile(samples, [0.025, 0.975], axis=0).tolist())


def main(folder):
    model = neural._load_model()
    records = [json.loads(line) for p in DATA_PATHS
               for line in p.read_text(encoding="utf8").splitlines() if line.strip()]
    cutoff = datetime.fromisoformat(START).replace(tzinfo=timezone.utc).timestamp()
    if (max(r["timestamp"] for r in records) >= cutoff
            or any(t >= cutoff for hist in model["elo_history"].values() for t, _ in hist)
            or model["metrics"]["trained_at"][:10] >= START
            or not np.isclose(model["gbm_weight"], 0.60)):
        raise ValueError("Comprobar modelo y fechas de corte")
    models = [model, dict(model, gbm_weight=0.65)]
    rows = []
    report = dict(metrics=["MAE", "Brier 1X2", "log loss"], weights=[0.6, 0.65],
                  start=START, end=END, numpy=np.__version__, leagues={},
                  model_sha256=hashlib.sha256(neural.MODEL_PATH.read_bytes()).hexdigest())
    for code, league in LEAGUES.items():
        path = folder / (code + ".csv")
        games = sorted(fixtures(path), key=lambda item: (item[0], item[1]["Time"]))
        ids = team_ids(records, games, league)
        subset = []
        for day, analysis, actual in replay(games, ids, league, freeze_day=False):
            seed = 15122026 + len(rows) + len(subset)
            subset.append((code, day, [score(m, analysis, actual, seed) for m in models]))
        rows.extend(subset)
        report["leagues"][code] = dict(summary(subset), clubs=len(ids),
                                       sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        print(code, len(subset), file=sys.stderr, flush=True)
    report["overall"] = summary(rows)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
