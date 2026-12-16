"""Reconstruye probabilidades y diagnóstico sin usar los resultados del día."""

import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from sofascore import simulation, neural
from sofascore.strength import strength
from training.collect_recalibration import LEAGUES
from training.validate_retrained import CODES, digest
from training.validate_weight import fixtures, replay

ROOT = Path(__file__).resolve().parents[1] / "backups"
DATA = ROOT / "recalibration_161226"


def espn():
    paths = sorted(DATA.glob("2026*.json"))
    if len(paths) != 106:
        raise ValueError("Faltan fechas")
    games = defaultdict(list)
    seen = set()
    for path in paths:
        for e in json.loads(path.read_text()):
            day = e["date"][:10]
            if not "2026-09-01" <= day <= "2026-12-15":
                continue
            if e["id"] in seen:
                raise ValueError(e["id"])
            seen.add(e["id"])
            row = {"Time": e["date"][11:16]}
            for side in ("Home", "Away"):
                team = e[side.lower()]
                row[side+"Team"] = team["team"]
                row["FT"+side[0]+"G"] = team["goals"]
                for col, key in (("S","totalShots"), ("ST","shotsOnTarget"),
                                 ("C","wonCorners"), ("F","foulsCommitted")):
                    row[side[0]+col] = team["stats"][key]
            games[e["league"]].append((day, row))
    if set(games) != LEAGUES:
        raise ValueError("Ligas incompletas")
    return games


def run_league(task):
    index, code, games, start = task
    games.sort(key=lambda item: (item[0], item[1]["Time"]))
    names = sorted({row[k] for _, row in games for k in ("HomeTeam","AwayTeam")})
    ids = {name: -i for i, name in enumerate(names, 1)}
    gaps = strength(games)
    if len(gaps) != len(games):
        raise ValueError("Partido duplicado")
    for _, row in games:
        # Igualar la disponibilidad de campos en ambos proveedores.
        for prefix in "HA":
            row[prefix+"Y"], row[prefix+"R"] = 2.34, 0
            row.pop(prefix+"xG", None)
    rows = []
    for day, analysis, goals in replay(games, ids, -1, start=start):
        if min(len(t["matches"]) for t in analysis["teams"].values()) < 5:
            continue
        h, a = [analysis["match"][s+"_team"]["name"] for s in ("home","away")]
        result = simulation.run_simulation(analysis, iterations=20000,
                                           seed=1600000 + index*10000 + len(rows))
        if not result.model["neural"]["applied"]:
            raise ValueError("Red inactiva")
        x, y = (result.samples[s+"_goals"] for s in ("home","away"))
        p = [float(np.mean(v)) for v in (x>y, x==y, x<y)]
        size = max(x.max(), y.max())+1
        independent = np.dot(np.bincount(x, minlength=size)/len(x),
                             np.bincount(y, minlength=size)/len(y))
        rows.append(dict(code=code, day=day, gap=gaps[day,h,a], probs=p,
                         outcome=1-int(np.sign(goals[0]-goals[1])),
                         zero=float(np.mean(x+y==0)), actual_zero=int(goals.sum()==0),
                         independent=independent, mean_goals=float(np.mean(x+y)),
                         actual_goals=int(goals.sum())))
    print(code, len(rows), flush=True)
    return rows


def main():
    tasks = [(i, code, [(d,r) for d,r in fixtures(ROOT/"candidate_20261216"/(code+".csv"))
                       if d <= "2026-11-07"], "2026-09-20") for i,code in enumerate(CODES)]
    with ProcessPoolExecutor(4) as pool:
        for label in ("fit", "test"):
            if label == "test":
                tasks = [(100+i,c,g,"2026-11-16") for i,(c,g) in enumerate(sorted(espn().items()))]
            rows = [row for group in pool.map(run_league,tasks) for row in group]
            (DATA/(label+".json")).write_text(json.dumps(dict(
                model=digest(neural.MODEL_PATH), rows=rows)))


if __name__ == "__main__":
    main()
