"""Comparación de 1X2 con la fuerza histórica. Ninguna cuota de la jornada en curso."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv, hashlib, json
from datetime import date
from itertools import groupby
from pathlib import Path
import numpy as np
from training.train_club_prior import PARAMS, State, predict, walk
from training.collect_club_prior import TOP, TEST, HOLD
from training.validate_engine_holdout import release, incorporate
from training.validate_strength_guard import summary
from training.train_neural import _table_context
from training.validate_weight import stats

OUT = Path(__file__).with_name("club_prior_holdout_20261217")


def params():
    raw = PARAMS.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "3e60e40ac4d6ee7e8f94af89c0090571a81a21eed79f4448a16c79ffcdc0160e"
    )
    return json.loads(raw)


def run(code, native=None):
    coef = params()
    old = release()
    history = defaultdict(list)
    table = defaultdict(Counter)
    ids = dict(native or {})
    prev = None
    rows = []
    for day, b in groupby(
        walk(code, range(7, 27 if native else 19), State()), key=lambda t: t[1]["day"]
    ):
        batch = list(b)
        if batch[0][0] != prev:
            table.clear()
            prev = batch[0][0]
        if prev in HOLD if not native else day >= date(2026, 11, 16):
            for i, g, x, y, n in batch:
                h, a = g["home"], g["away"]
                new = predict(x[1], coef["history"]["coef"])
                scores = predict(x[0], coef["scores"]["coef"])
                base = [None] * 3
                if n >= 5:
                    match = dict(
                        tournament=dict(id=TOP.get(code, 999999)),
                        start_timestamp=(day - date(1970, 1, 1)).days * 86400,
                    )
                    data = dict(match=match, teams={}, standings={}, use_neural=True)
                    for s, t in (("home", h), ("away", a)):
                        if native:
                            assert t in native
                        match[s + "_team"] = dict(
                            id=ids.setdefault(t, -len(ids) - 1), name=t
                        )
                        prior = history[t][:10]
                        assert len(prior) >= 5 and prior[0]["date"] < day.isoformat()
                        data["teams"][s] = dict(name=t, matches=prior)
                        standing = _table_context(table, t)
                        data["standings"][s] = dict(
                            standing, matches=standing["matches_played"]
                        )
                    result = old.run_simulation(data, 10000, 42)
                    v = result.samples["home_goals"] - result.samples["away_goals"]
                    base = [(v > 0).mean(), (v == 0).mean(), (v < 0).mean()]
                rows.append([code, day.isoformat(), h, a, n, y, *scores, *new, *base])
        for _, g, _, _, _ in batch:
            game = dict(
                date=day.isoformat() + "T00:00:00+00:00",
                home=[g["home"], g["hg"]] + [None] * 4,
                away=[g["away"], g["ag"]] + [None] * 4,
            )
            incorporate(game, history, table)
            try:
                values = [stats(g["row"], k) for k in "HA"]
            except (TypeError, KeyError, ValueError):
                continue
            for j, s in enumerate(("home", "away")):
                r = history[g[s]][0]
                r.update(stats_available=True)
                for k, v in values[j].items():
                    if k == "xg" and (not native or v is None):
                        continue
                    if k == "xg":
                        r["xg_for"] = v
                        r["xg_against"] = values[1 - j][k]
                        continue
                    r[k] = v
                    r[k + "_against"] = values[1 - j][k]
    return rows


def evaluate(rows, paired):
    y = np.array([r[5] for r in rows])
    modes = ["scores", "history"] + (["v212"] if paired else [])
    p = np.array([r[6:] for r in rows], dtype=float).reshape(-1, 3, 3)[:, : len(modes)]
    assert np.isfinite(p).all() and np.allclose(p.sum(2), 1)
    hit = p.argmax(2) == y[:, None]
    loss = ((p - np.eye(3)[y, None]) ** 2).sum(2)
    blocks = defaultdict(list)
    for i, r in enumerate(rows):
        blocks[date.fromisoformat(r[1]).isocalendar()[:2]].append(i)
    totals = np.array(
        [[len(ix), *hit[ix].sum(0), *loss[ix].sum(0)] for ix in blocks.values()]
    )
    boot = totals[
        np.random.default_rng(171226).integers(len(totals), size=(5000, len(totals)))
    ].sum(1)
    rates, bs = np.split(boot[:, 1:] / boot[:, :1], 2, axis=1)
    bounds = lambda x: np.quantile(x, [0.025, 0.975]).tolist()
    return dict(
        n=len(y),
        actual=np.bincount(y).tolist(),
        weeks=len(blocks),
        metrics={m: summary(p[:, i], y) for i, m in enumerate(modes)},
        accuracy95=bounds(rates[:, 1]),
        delta95={
            m: dict(
                accuracy=bounds(rates[:, 1] - rates[:, i]),
                brier=bounds(bs[:, 1] - bs[:, i]),
            )
            for i, m in enumerate(modes)
            if i != 1
        },
    )


def main():
    with ProcessPoolExecutor(4) as pool:
        rows = [r for group in pool.map(run, TEST) for r in group]
    assert len(rows) == len(set(tuple(r[:4]) for r in rows))
    report = dict(
        all=evaluate(rows, False), paired=evaluate([r for r in rows if r[4] >= 5], True)
    )
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    with OUT.with_suffix(".csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            "league day home away prior y scores_h scores_d scores_a new_h new_d new_a v212_h v212_d v212_a".split()
        )
        writer.writerows(rows)


if __name__ == "__main__":
    main()
