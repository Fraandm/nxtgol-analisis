"""Entrenamiento de goles sin tiros, cuotas ni Elo. Corte estricto 2025."""

from collections import Counter, defaultdict
from datetime import date
from itertools import groupby
import hashlib, json
import numpy as np
from sofascore import score_only
from training.collect_ratings import TRAIN, TEST, fetch
from training.train_league_ratings import games
from training.train_neural import _table_context
from training.validate_engine_holdout import incorporate

HOLD = [c for c in TRAIN if c not in ("USA", "BRA")]


def replay(code, start, until):
    fetch(code)
    history = defaultdict(list)
    table = defaultdict(Counter)
    ids = {}
    last = None
    for d, b in groupby(games(code, until), key=lambda g: g["day"]):
        batch = list(b)
        if last != batch[0]["season"]:
            table.clear()
            last = batch[0]["season"]
        for g in batch:
            if d < start:
                continue
            match = dict(
                tournament=dict(id=999999),
                start_timestamp=(d - date(1970, 1, 1)).days * 86400,
                status_type="notstarted",
            )
            data = dict(match=match, standings={}, teams={}, use_neural=True)
            for s in ("home", "away"):
                name = g[s][0]
                match[s + "_team"] = dict(
                    id=ids.setdefault(name, -len(ids) - 1), name=name
                )
                prior = history[name][:10]
                assert not prior or prior[0]["date"] < d.isoformat()
                data["teams"][s] = dict(name=name, matches=prior)
                t = _table_context(table, name)
                data["standings"][s] = dict(t, matches=t["matches_played"])
            yield g, data
        for g in batch:
            row = dict(
                date=d.isoformat() + "T00:00:00+00:00",
                home=g["home"] + [None] * 4,
                away=g["away"] + [None] * 4,
            )
            incorporate(row, history, table)


def fit(x, y, k):
    coeff = np.zeros(x.shape[1])
    reg = np.eye(x.shape[1]) * k
    reg[:2, :2] = 0
    for _ in range(40):
        p = np.exp(x @ coeff)
        step = np.linalg.solve(
            x.T @ (x * p[:, None]) + reg, x.T @ (p - y) + reg @ coeff
        )
        coeff -= step
        if abs(step).max() < 1.0e-8:
            return coeff
    raise ValueError("Sin convergencia")


def main():
    rows = {"table": [], "form": []}
    for c in TRAIN + TEST:
        for g, data in replay(c, date(2013, 1, 1), date(2026, 1, 1)):
            x = score_only.design(data)
            if x is None:
                continue
            target = [g[s][1] for s in ("home", "away")]
            if x.shape[1] == 24:
                rows["table"].append((g["day"].year, x, target))
                x = x[:, [0, 1, *range(2, 10), *range(13, 21)]]
            rows["form"].append((g["day"].year, x, target))
    params = {}
    for name, r in rows.items():
        x = np.concatenate([t[1] for t in r])
        y = np.concatenate([t[2] for t in r])
        train = np.repeat([t[0] < 2024 for t in r], 2)
        dev = {}
        for k in (10, 100, 1000, 5000):
            w = fit(x[train], y[train], k)
            p = np.exp(x[~train] @ w)
            dev[k] = float((p - y[~train] * np.log(p)).mean())
        k = min(dev, key=dev.get)
        params[name] = dict(
            n=len(r),
            dev=int((~train).sum() // 2),
            penalty=k,
            loss=dev,
            coef=fit(x, y, k).tolist(),
        )
        print(name, len(r), k, dev[k])
    raw = json.dumps(params, indent=1) + "\n"
    score_only.MODEL.write_text(raw, encoding="utf8")
    print(hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    main()
