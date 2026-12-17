"""Validación retrospectiva pareada. Ejecutar desde la raíz con -m training.validate_engine_holdout."""
import csv
import hashlib
import json
import subprocess
import sys
import types
from collections import Counter, defaultdict
from datetime import datetime
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore import simulation
from sofascore.calibration import calibration
from training.collect_engine_holdout import DATA, NEW, EXTERNAL, START, END, URL
from training.train_neural import _table_context

REF = "87d3fe16d8373b57aa28e156a5a237263152bfc5"
CUTOFF = "2026-11-16"
SEEDS = [42, 7, 2026]
N = 10000
SIDES = ("home", "away")
METRICS = ("accuracy", "brier", "log_loss", "macro_ece")
# La liga portuguesa ya participó en otra reserva. Excluir también Argentina.
OTHER = EXTERNAL - {"715", "3904"}


def release():
    for file in ("neural.py", "gbm.py", "basic_rates.py", "normalize.py", "models/neural_model.npz"):
        subprocess.run(["git", "diff", "--exit-code", "--quiet", REF, "--", "sofascore/"+file], check=True)
    source = subprocess.check_output(["git", "show", REF+":sofascore/simulation.py"])
    mod = types.ModuleType("sofascore._release212")
    mod.__package__ = "sofascore"
    sys.modules[mod.__name__] = mod
    exec(compile(source, "v2.1.2/simulation.py", "exec"), mod.__dict__)
    return mod


def team_stats(team):
    if any(x is None for x in team[2:]):
        return {}
    shots, target, corners, fouls = map(float, team[2:])
    if not 0 <= target <= shots or min(corners, fouls) < 0:
        return {}
    return dict(shots=shots, shots_on_target=target, corners=corners, fouls=fouls)


def incorporate(game, history, table):
    for side, rival in (("home", "away"), ("away", "home")):
        team, opp = game[side], game[rival]
        own, other = team[1], opp[1]
        table[team[0]].update(matches=1, goals_for=own, goals_against=other,
                              points=3 if own > other else int(own == other))
        row = dict(home=side == "home", date=game["date"][:10], start_time=game["date"],
                   goals_for=own, goals_against=other, stats_available=False)
        a, b = team_stats(team), team_stats(opp)
        if a and b and a["shots"] + b["shots"] > 0:
            row.update(a, stats_available=True)
            row.update({k+"_against": v for k, v in b.items()})
        history[team[0]].insert(0, row)


def fixtures(games, counts):
    for league, rows in groupby(sorted(games, key=lambda g:(g["league"], g["date"])),
                                key=lambda g:g["league"]):
        history, table = defaultdict(list), defaultdict(Counter)
        for day, group in groupby(rows, key=lambda g:g["date"][:10]):
            batch = list(group)
            for game in batch:
                if day == END.isoformat() and league in NEW:
                    sample = "day16"
                elif CUTOFF <= day < END.isoformat() and league in OTHER:
                    sample = "external"
                else:
                    continue
                ids = {s:game[s][0] for s in SIDES}
                if min(len(history[t]) for t in ids.values()) < 5:
                    counts[sample+"_insufficient"] += 1
                    continue
                stamp = datetime.fromisoformat(game["date"].replace("Z", "+00:00")).timestamp()
                # ESPN y SofaScore tienen espacios de identificadores distintos.
                match = dict(start_timestamp=stamp, tournament={"id":999999})
                data = dict(match=match, teams={}, standings={}, use_neural=True)
                for s, t in ids.items():
                    match[s+"_team"] = dict(id=-int(t), name=t)
                    previous = history[t][:10]
                    assert all(r["date"] < day for r in previous)
                    data["teams"][s] = dict(matches=previous, name=t)
                    standing = _table_context(table, t)
                    standing["matches"] = standing["matches_played"]
                    data["standings"][s] = standing
                yield sample, game, data
            # Congelar la jornada completa antes de incorporar cualquier desenlace.
            for game in batch:
                incorporate(game, history, table)


def forecast(old, data):
    new = simulation.run_simulation(data, N, SEEDS[0])
    result = new.summary()
    forecasts = [result["probabilities"]["winner"]]
    for seed in SEEDS:
        before = old.run_simulation(data, N, seed)
        if seed == SEEDS[0]:
            for side in SIDES:
                np.testing.assert_array_equal(before.samples[side+"_goals"], new.samples[side+"_goals"])
        forecasts.append(before.summary()["probabilities"]["winner"])
    p = np.array([[w[k] for k in ("home", "draw", "away")] for w in forecasts])
    assert np.allclose(p.sum(axis=1), 1, atol=.0002)
    return (p/p.sum(axis=1, keepdims=True)).tolist(), new.model["neural"].get("attack_model", "full")


def metrics(p, y):
    error = p - np.eye(3)[y]
    return np.array([(p.argmax(1)==y).mean(), (error**2).sum(1).mean(),
                     -np.log(np.maximum(p[np.arange(len(y)), y], 1e-15)).mean(),
                     np.mean([np.abs(np.bincount(np.minimum((p[:,k]*5).astype(int),4),
                                                weights=error[:,k])).sum()/len(y) for k in range(3)])])


def summary(rows, intervals=False):
    y = np.array([r["outcome"] for r in rows])
    p = np.array([r["probabilities"] for r in rows])
    labels = ["new", "v212_seed42", "v212_seed7", "v212_seed2026"]
    scores = {name:dict(zip(METRICS, metrics(p[:,i], y).tolist())) for i,name in enumerate(labels)}
    hit = p.argmax(2) == y[:,None]
    result = dict(matches=len(y), days=len(set(r["day"] for r in rows)),
                  leagues=Counter(r["league"] for r in rows), routes=Counter(r["route"] for r in rows),
                  scores=scores, correct=hit.sum(0).tolist(),
                  changed=int((p[:,0].argmax(1)!=p[:,1].argmax(1)).sum()),
                  wins=int((hit[:,0] & ~hit[:,1]).sum()), losses=int((~hit[:,0] & hit[:,1]).sum()),
                  calibration={labels[i]:calibration(p[:,i], y) for i in [0,1]})
    if intervals:
        days = np.array([r["day"] for r in rows])
        blocks = [np.where(days==d)[0] for d in sorted(set(days))]
        rng = np.random.default_rng(16122026)
        samples = []
        for pick in rng.integers(0, len(blocks), size=(5000,len(blocks))):
            j = np.concatenate([blocks[b] for b in pick])
            samples.append(metrics(p[j,0], y[j])-metrics(p[j,1], y[j]))
        result["paired_new_minus_v212_ci95"] = dict(zip(METRICS,np.quantile(samples,[.025,.975],axis=0).T.tolist()))
    return result


def export_pairs(rows):
    path = Path(__file__).with_name("engine_pairs_20261216.csv")
    with path.open("w", newline="", encoding="utf8") as f:
        out = csv.writer(f)
        out.writerow(["sample", "day_utc", "espn_event", "espn_league", "route", "actual"] +
                     [f"{name}_{side}" for name in ("new","v212_42","v212_7","v212_2026")
                      for side in ("home","draw","away")])
        for row in rows:
            out.writerow([row["sample"], row["day"], row["id"], row["league"], row["route"],
                          "1X2"[row["outcome"]]] + [v for p in row["probabilities"] for v in p])


def main():
    old = release()
    paths = sorted(DATA.glob("2026*.json"))
    assert len(paths) == (END-START).days + 1
    games = [g for path in paths for g in json.loads(path.read_bytes())]
    assert len(games)==len({g["id"] for g in games})
    counts, rows = Counter(), []
    for sample, game, data in fixtures(games, counts):
        prob, route = forecast(old, data)
        y = 1-int(np.sign(game["home"][1]-game["away"][1]))
        rows.append(dict(sample=sample, id=game["id"], league=game["league"], day=game["date"][:10],
                         outcome=y, probabilities=prob, route=route))
    report = dict(baseline=REF, iterations=N, seeds=SEEDS, numpy=np.__version__, source=URL,
                  history_start=START.isoformat(), external_start=CUTOFF, day16_date=END.isoformat(),
                  excluded=counts, sha256={str(f):hashlib.sha256(f.read_bytes()).hexdigest()
                  for f in [Path("sofascore/simulation.py"),Path("sofascore/goal_distribution.py"),
                            Path("sofascore/models/neural_model.npz")]},
                  input_digest=hashlib.sha256(b"".join(f.read_bytes() for f in paths)).hexdigest())
    for name in ("day16","external"):
        group = [r for r in rows if r["sample"]==name]
        report[name] = summary(group, name=="external")
        print(name,{k:v for k,v in report[name].items() if k!="calibration"},flush=True)
    report["pooled_descriptive"] = summary(rows)
    export_pairs(rows)
    (DATA/"pairs.json").write_text(json.dumps(rows,indent=2),encoding="utf8")
    Path(__file__).with_name("engine_holdout_20261216.json").write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
