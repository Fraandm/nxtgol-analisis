"""Panel por temporada. Comparar información local, media de liga y rivales."""

from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import json
import numpy as np
from training.collect_andes import ROOT, CODES
from training.collect_market import LEAGUES, fetch
from training.collect_club_prior import season
from training.train_club_prior import games
from training.validate_engine_holdout import team_stats, incorporate, release, metrics
from training.train_experimental_strength import evidence, target, fit
from training.opponent import transform, lines
from sofascore.experimental_strength import predict

KEYS = ("shots", "shots_on_target", "fouls", "corners")
OUT = Path(__file__).with_name("andes_20261217")


def europe(code, i):
    fetch((season(i), code))
    for idx, g in enumerate(games(code, i)):
        event = dict(date=g["day"].isoformat(), id=idx, league=code)
        for side, prefix in [("home", "H"), ("away", "A")]:
            event[side] = [g[side], g[prefix.lower() + "g"]] + [
                g["row"].get(prefix + k) or None for k in ("S", "ST", "C", "F")
            ]
        yield event


def values(g):
    teams = [g[s] for s in ("home", "away")]
    try:
        stats = [team_stats(t) for t in teams]
    except ValueError:
        return None
    if not all(stats) or sum(s["shots"] for s in stats) == 0:
        return None
    return np.array(
        [[*[s[k] for k in KEYS], t[1]] for s, t in zip(stats, teams)], float
    )


def panel(events):
    base = np.array([[14, 5, 12, 6, 1.5], [11, 4, 13, 5, 1.1]])
    total = base * 20
    count = 20
    history = defaultdict(list)
    for day, chunk in groupby(events, key=lambda g: g["date"][:10]):
        batch = list(chunk)
        league = total / count
        pending = []
        for g in batch:
            y = values(g)
            ids = [g[s][0] for s in ("home", "away")]
            if all(len(history[t]) >= 5 for t in ids):
                recent = [history[t][-10:] for t in ids]
                form = np.array(
                    [np.mean([row[0] for row in past], 0) for past in recent]
                )
                rivals = np.array(
                    [
                        np.mean(
                            [
                                np.sum([v[0] for v in history[r][-10:]], 0)
                                / (len(history[r][-10:]) + 6)
                                for _, r in past
                            ],
                            0,
                        )
                        for past in recent
                    ]
                )
                # Primeras cinco columnas a favor y cinco concedidas.
                local = np.column_stack((form[:, :5], form[::-1, 5:]))
                context = np.column_stack((local, league))
                adjusted = np.column_stack((context, rivals[:, 5:], rivals[::-1, :5]))
                yield g, (local, context, adjusted), y
            if y is not None:
                pending.append((ids, y))
        for ids, y in pending:
            for j, t in enumerate(ids):
                history[t].append(
                    (np.r_[y[j] - base[j], y[1 - j] - base[1 - j]], ids[1 - j])
                )
            total += y
            count += 1


def train(rows, m):
    x = np.stack([r[1][m] for r in rows])
    y = np.stack([r[2] for r in rows])
    mask = np.array([r[0]["date"] < "2024-07-01" for r in rows])
    mu = x[mask].mean((0, 1))
    sd = x[mask].std((0, 1)).clip(0.05)
    a, b = transform(x, mu, sd)
    labels = (1 - np.sign(y[:, 0, -1] - y[:, 1, -1])).astype(int)
    w = fit(np.zeros((mask.sum(), 3)), a[mask], labels[mask], 100)
    z = b[mask]
    truth = y[:, :, :4].sum(1)
    penalty = np.eye(z.shape[1]) * 200
    penalty[0, 0] = 0
    coef = np.linalg.solve(z.T @ z + penalty, z.T @ truth[mask])
    return mu, sd, w, coef, np.sort(truth[~mask] - b[~mask] @ coef, axis=0)


def forecast(x, params):
    mu, sd, w, coef, res = params
    a, b = transform(x, mu, sd)
    means = b @ coef
    p = predict(0, a, w)
    over = np.stack(
        [
            1 - np.searchsorted(res[:, i], lines[i] - means[:, i, None]) / len(res)
            for i in range(4)
        ],
        axis=1,
    )
    return p, means, over


def develop():
    rows = [
        r
        for c in LEAGUES
        for i in range(19, 25)
        for r in panel(europe(c, i))
        if r[2] is not None
    ]
    print("development", len(rows), flush=True)
    params = {f"p{m}_{j}": v for m in range(3) for j, v in enumerate(train(rows, m))}
    np.savez_compressed(ROOT / "params.npz", **params)
    export_local(params)


def export_local(params):
    from sofascore.volume import LOCAL_MODEL

    np.savez_compressed(
        LOCAL_MODEL,
        mu=params["p0_0"],
        sd=params["p0_1"],
        beta=params["p0_3"],
        errors=params["p0_4"],
        lines=lines[:4],
    )


if __name__ == "__main__":
    develop()
