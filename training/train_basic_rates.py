"""Ajuste de goles, tiros a puerta sin gol y remates desviados por separado."""
import csv
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from sofascore.basic_rates import features
from training.validate_retrained import CODES
from training.validate_weight import replay

DATA = Path(__file__).resolve().parents[1] / "backups" / "sparse_goals"


def samples(season, code):
    games = []
    with (DATA / f"{season}_{code}.csv").open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if not all(row.get(k) for k in "Date Time HS AS HST AST HC AC HF AF HY AY HR AR FTHG FTAG".split()):
                continue
            day = datetime.strptime(row["Date"], "%d/%m/%Y").date().isoformat()
            row.pop("HxG", None)
            row.pop("AxG", None)
            games.append((day, row))
    games.sort(key=lambda t: (t[0],t[1]["Time"]))
    names = sorted({r[k] for _,r in games for k in ("HomeTeam","AwayTeam")})
    ids = {name: -i for i,name in enumerate(names,1)}
    rows = {(d,r["HomeTeam"],r["AwayTeam"]):r for d,r in games}
    if len(rows) != len(games):
        raise ValueError(code)
    start = next(d for i,(d,_) in enumerate(games)
                 if len({r[k] for _,r in games[:i] for k in ("HomeTeam","AwayTeam")}) == len(names))
    first_day = (datetime.fromisoformat(start) + timedelta(days=1)).date().isoformat()
    for day, analysis, goals in replay(games, ids, 999999, start=first_day):
        x = features(analysis)
        if x is None:
            continue
        h,a = [analysis["match"][s+"_team"]["name"] for s in ("home","away")]
        row = rows[day,h,a]
        target = []
        for side,g in zip("HA",goals):
            shots, on = int(row[side+"S"]), int(row[side+"ST"])
            target.append([g, max(0,on-g), max(0,shots-on)])
        yield day, analysis, x, np.array(target)


def fit():
    pairs = [(x,y) for season in ("2324","2425") for code in CODES
             for _,_,x,y in samples(season,code)]
    x,y = [np.vstack(v) for v in zip(*pairs)]
    print(f"Partidos de ajuste: {len(pairs)}")
    scale = x.std(axis=0)
    scale[0] = 1
    center = x.mean(axis=0)
    center[0] = 0
    x = (x-center)/scale
    penalty = np.eye(x.shape[1])*100
    penalty[0,0] = 0
    weights = []
    for target in y.T:
        w = np.zeros(x.shape[1])
        w[0] = np.log(target.mean())
        for _ in range(40):
            mu = np.exp(x @ w)
            step = np.linalg.solve(x.T @ (mu[:,None]*x)+penalty, x.T@(mu-target)+penalty@w)
            w -= step
            if np.max(np.abs(step)) < 1e-9:
                break
        else:
            raise ValueError("Sin convergencia")
        w /= scale
        w[0] -= center @ w
        weights.append(w)
    return np.array(weights).T


if __name__ == "__main__":
    print(repr(fit().round(9).tolist()))
