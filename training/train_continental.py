"""Pruebas europeas por temporada, sin utilizar información de la fecha actual."""

from collections import defaultdict, Counter
from itertools import groupby
import json, hashlib
from datetime import datetime
from pathlib import Path
import numpy as np
from training.collect_continental import ROOT, LEAGUES, CUPS
from training.validate_engine_holdout import incorporate, metrics
from training.train_experimental_strength import fit, target
from training.andes import values
from sofascore.continental import design, UEFA, MAJOR
from sofascore.club_prior import predict

from sofascore.continental import PARAMS


def stream(season, codes):
    events = []
    for year in [season, season + 1]:
        for c in (*LEAGUES, *CUPS):
            raw = json.loads((ROOT / f"{c}_{year}.json").read_bytes())
            events.extend(
                g for g in raw if f"{season}-07" <= g["date"] < f"{season+1}-07"
            )
    assert len({g["id"] for g in events}) == len(events)
    tids = dict(zip(CUPS, UEFA))
    tids.update(zip(LEAGUES, (*MAJOR, *range(-20, -5))))
    hist = defaultdict(list)
    table = defaultdict(Counter)
    first = {}
    for day, chunk in groupby(
        sorted(events, key=lambda g: g["date"]), lambda g: g["date"][:10]
    ):
        batch = list(chunk)
        for g in batch:
            c = g["league"]
            if c not in codes or day < f"{season}-09":
                continue
            stamp = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).timestamp()
            match = dict(
                tournament=dict(id=tids[c]),
                status_type="notstarted",
                start_timestamp=stamp,
            )
            data = dict(match=match, teams={}, standings={}, use_neural=True)
            for s in ("home", "away"):
                t = g[s][0]
                match[s + "_team"] = dict(name=t, id=-int(t))
                data["teams"][s] = dict(name=t, matches=hist[t][:10])
            label = target(g)
            if g["extra"]:
                if (g["leg"] or {}).get("value") == 2:
                    prior = first.get((c, g["away"][0], g["home"][0]))
                    if prior is None:
                        raise ValueError(g["id"])
                    label = target(prior)
                else:
                    label = 1
            actual = values(g) if not g["extra"] else None
            yield g, data, design(data), label, actual
        for g in batch:
            if g["extra"]:
                continue
            if (g["leg"] or {}).get("value") == 1:
                first[g["league"], g["home"][0], g["away"][0]] = g
            incorporate(g, hist, table)
            for s in ("home", "away"):
                hist[g[s][0]][0]["tournament_id"] = tids[g["league"]]


def train():
    rows = [
        (i, x, y, v) for i in range(2019, 2025) for _, d, x, y, v in stream(i, CUPS)
    ]
    m = np.array([i < 2024 for i, *_ in rows])
    x = np.stack([r[1][0] for r in rows])
    y = np.array([r[2] for r in rows])
    offset = np.zeros((len(y), 3))
    dev = {}
    for k in (2, 10, 50, 200):
        w = fit(offset[m], x[m], y[m], k)
        dev[k] = metrics(predict(x[~m], w), y[~m]).tolist()
    reg = min(dev, key=lambda k: dev[k][2])
    result = dict(
        n=len(rows), dev=dev, penalty=reg, coef=fit(offset, x, y, reg).tolist()
    )
    z = np.stack([r[1][1] for r in rows if r[3] is not None])
    target_counts = np.stack([r[3][:, :4].sum(0) for r in rows if r[3] is not None])
    train_mask = np.array([r[0] < 2024 for r in rows if r[3] is not None])
    v = z[train_mask]
    penalty = np.eye(v.shape[1]) * 100
    penalty[0, 0] = 0
    beta = np.linalg.solve(v.T @ v + penalty, v.T @ target_counts[train_mask])
    errors = target_counts[~train_mask] - z[~train_mask] @ beta
    result.update(beta=beta.tolist(), errors=np.sort(errors, axis=0).tolist())
    raw = json.dumps(result, indent=1) + "\n"
    PARAMS.write_text(raw, encoding="utf8")
    print(len(y), len(z), reg, dev[reg], hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    train()
