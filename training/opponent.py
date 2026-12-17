"""Aislar la aportación del nivel del rival en un panel cronológico de liga."""

from collections import defaultdict
from itertools import groupby
from pathlib import Path
import json
import numpy as np
from training.train_club_prior import games
from training.collect_club_prior import fetch, season
from training.train_discipline import CODES
from training.validate_weight import stats, replay
from training.validate_engine_holdout import release, metrics
from training.train_experimental_strength import fit
from sofascore.experimental_strength import predict
from sofascore.simulation import OVER_UNDER_LINES
from sofascore.volume import KEYS

OUT = Path(__file__).with_name("opponent_20261217")
lines = np.array([OVER_UNDER_LINES[k] for k in KEYS])


def panel(code, end):
    # Medias por localía, forma propia y forma ajustada en paralelo.
    baseline = np.array([[14, 5, 12, 6, 2, 1.5], [11, 4, 12, 5, 2, 1.1]], float)
    state = defaultdict(lambda: np.zeros((2, 2, 6)))
    n = defaultdict(int)
    for year in range(7, end):
        fetch((season(year), code))
        for v in state.values():
            v *= 0.68
        for d, b in groupby(games(code, year), lambda g: g["day"]):
            batch = list(b)
            updates = []
            for g in batch:
                h, a = g["home"], g["away"]
                try:
                    y = np.array([[stats(g["row"], s)[k] for k in KEYS] for s in "HA"])
                except (ValueError, TypeError, KeyError):
                    continue
                if not np.isfinite(y).all() or y.min() < 0 or (y[:, 1] > y[:, 0]).any():
                    continue
                val = np.column_stack((y, [g["hg"], g["ag"]]))
                own = np.stack((state[h][:, 0], state[a][:, 0]), axis=1)
                against = np.stack((state[a][:, 1], state[h][:, 1]), axis=1)
                if code == "SC0" or min(n[h], n[a]) >= 5:
                    x = np.concatenate(
                        (np.broadcast_to(baseline, own.shape), own, against), axis=2
                    )
                    yield year, d.isoformat(), g, x, val
                residual = val - baseline - own
                residual[1] -= against[1]
                allowed = val - baseline - against
                allowed[1] -= own[1]
                updates.append((h, a, val, np.stack((residual, allowed), axis=1)))
            for h, a, val, delta in updates:
                for i, t in enumerate((h, a)):
                    state[t][:, 0] += 0.069 * delta[:, 0, i]
                    state[t][:, 1] += 0.069 * delta[:, 1, 1 - i]
                    n[t] += 1
                baseline += 0.008 * (val - baseline)


def design(x):
    diff = x[:, 0] - x[:, 1]
    pace = x.sum(1)
    win = np.column_stack(
        (diff, np.zeros(len(x)), np.zeros_like(pace), np.ones(len(x)))
    )
    draw = np.column_stack(
        (np.zeros_like(diff), np.ones(len(x)), pace, np.zeros(len(x)))
    )

    # Dos interceptos separados.
    return np.stack([win / 2, draw, -win / 2], axis=1)


def transform(x, mu, sd):
    z = (x - mu) / sd
    return design(z), np.column_stack((np.ones(len(x)), z.sum(1)))


def train(rows, mode):
    x = np.array([r[3][mode] for r in rows])
    y = np.array([r[4] for r in rows])
    train_mask = np.array([r[0] < 14 for r in rows])
    mu = x[train_mask].mean((0, 1))
    sd = x[train_mask].std((0, 1)).clip(0.01)
    a, b = transform(x, mu, sd)
    labels = (1 - np.sign(y[:, 0, -1] - y[:, 1, -1])).astype(int)
    w = fit(np.zeros((len(a[train_mask]), 3)), a[train_mask], labels[train_mask], 70)
    z = b[train_mask]
    target = y[:, :, :5].sum(1)
    ridge = np.eye(z.shape[1]) * 100
    ridge[0, 0] = 0
    beta = np.linalg.solve(z.T @ z + ridge, z.T @ target[train_mask])
    residual = target[~train_mask] - b[~train_mask] @ beta
    return mu, sd, w, beta, np.sort(residual, axis=0)


def forecast(rows, mode, params):
    mu, sd, w, beta, res = params
    a, b = transform(np.array([r[3][mode] for r in rows]), mu, sd)
    p = predict(0, a, w)
    mean = b @ beta
    over = np.stack(
        [
            1 - np.searchsorted(res[:, i], lines[i] - mean[:, i, None]) / len(res)
            for i in range(len(KEYS))
        ],
        axis=1,
    )
    return p, mean, over


def reference(rows):
    old = release()
    pred = {}
    for year in range(16, 19):
        records = [
            (d, dict(g["row"], Time="12:00", HxG=None, AxG=None))
            for i, d, g, _, _ in rows
            if i == year
        ]
        names = sorted({r[s + "Team"] for _, r in records for s in ("Home", "Away")})
        ids = {n: -i for i, n in enumerate(names, 1)}
        start = (
            max(
                min(d for d, r in records if n in (r["HomeTeam"], r["AwayTeam"]))
                for n in names
            )
            + "Z"
        )
        for d, data, _ in replay(records, ids, 999999, start=start):
            if min(len(t["matches"]) for t in data["teams"].values()) < 5:
                continue
            sim = old.run_simulation(data, 10000, 42).samples
            delta = sim["home_goals"] - sim["away_goals"]
            counts = np.array([sim["total_" + k] for k in KEYS])
            pred[d, *[data["teams"][s]["name"] for s in ("home", "away")]] = (
                [np.mean(delta > 0), np.mean(delta == 0), np.mean(delta < 0)],
                counts.mean(1),
                (counts[:, :, None] > lines[:, None, :]).mean(1),
            )
    return pred


def main():
    train_rows = [r for c in CODES for r in panel(c, 16) if r[0] >= 8]
    params = [train(train_rows, m) for m in range(2)]
    rows = [r for r in panel("SC0", 19) if r[0] >= 16]
    ref = reference(rows)

    def key(r):
        return r[1], r[2]["home"], r[2]["away"]

    paired = [r for r in rows if key(r) in ref]
    assert len(paired) == len(ref)
    report = dict(
        development=len(train_rows), all_matches=len(rows), paired=len(paired)
    )
    for block, sample in [("all", rows), ("common", paired)]:
        outputs = {
            name: forecast(sample, m, params[m])
            for m, name in enumerate(["raw", "adjusted"])
        }
        if block == "common":
            outputs["v212"] = tuple(map(np.array, zip(*(ref[key(r)] for r in sample))))
        y = np.stack([r[4] for r in sample])
        labels = (1 - np.sign(y[:, 0, -1] - y[:, 1, -1])).astype(int)
        actual = y[:, :, :5].sum(1)
        truth = actual[:, :, None] > lines
        report[block] = {}
        for name, (p, mean, over) in outputs.items():
            assert np.allclose(p.sum(1), 1)
            err = mean - actual
            result = dict(
                outcome=metrics(p, labels).tolist(),
                draw=[float(p[:, 1].mean()), float((labels == 1).mean())],
            )
            for i, k in enumerate(KEYS):
                result[k] = [
                    float(((over[:, i] >= 0.5) == truth[:, i]).mean()),
                    float(abs(err[:, i]).mean()),
                    float(err[:, i].var()),
                    float(((over[:, i] - truth[:, i]) ** 2).mean()),
                ]
            report[block][name] = result
            print(
                block,
                name,
                np.round(result["outcome"], 4),
                np.round([result[k][0] for k in KEYS], 4),
            )
        days, ix = np.unique([r[1] for r in sample], return_inverse=True)

        def hits(name):
            p, _, over = outputs[name]
            return np.column_stack(
                (p.argmax(1) == labels, ((over >= 0.5) == truth).mean(2))
            )

        for other in outputs:
            if other == "adjusted":
                continue
            diff = hits("adjusted") - hits(other)
            totals = np.zeros((len(days), 7))
            np.add.at(totals, ix, np.column_stack((np.ones(len(ix)), diff)))
            rng = np.random.default_rng(171226)
            boot = totals[rng.integers(len(days), size=(5000, len(days)))].sum(1)
            report[block]["delta95_" + other] = np.quantile(
                boot[:, 1:] / boot[:, :1], [0.025, 0.975], axis=0
            ).T.tolist()
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
