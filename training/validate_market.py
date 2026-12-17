"""Prueba retrospectiva 2022/23. No excluir partidos por cuotas ausentes."""

from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import date
from itertools import groupby
import json
import hashlib
from pathlib import Path
import numpy as np

from training.train_market import PARAMS, replay, predict
from training.collect_market import DEV, TEST, RESERVE, ROOT
from training.validate_engine_holdout import release, incorporate
from training.train_neural import _table_context
from training.validate_strength_guard import summary
from training.validate_weight import stats

OUT = Path(__file__).with_name("market_holdout_20261216")
MODES = ["ratings", "raw", "market", "combined", "v212"]


def params():
    raw = PARAMS.read_bytes().replace(b"\r\n", b"\n")
    assert (
        hashlib.sha256(raw).hexdigest()
        == "b278c9db941b73b017a387218ed19ac77471414c7f3e5d1ef66ebc80a421d866"
    )
    return json.loads(raw)


def run(code):
    weights = params()
    old = release()
    history, table = defaultdict(list), defaultdict(Counter)
    ids = {}
    rows = []
    season = None
    for d, group in groupby(replay(code, DEV + TEST), key=lambda r: r[1]["day"]):
        games = list(group)
        if season != games[0][0]:
            season = games[0][0]
            table.clear()
        if season in TEST:
            for _, g, z, m, y in games:
                h, a = g["home"][0], g["away"][0]
                rating = predict(np.zeros(3), z, weights["ratings"]["weights"])
                raw = market = combined = rating
                if m is not None:
                    offset, x = m
                    raw = np.exp(offset)
                    market = predict(offset, x, weights["market"]["weights"])
                    combined = predict(
                        offset,
                        np.concatenate([x, z], axis=1),
                        weights["combined"]["weights"],
                    )
                n = min(len(history[h]), len(history[a]))
                base = [None] * 3
                if n >= 5:
                    match = dict(
                        tournament={"id": 999999},
                        start_timestamp=(d - date(1970, 1, 1)).days * 86400,
                    )
                    data = dict(match=match, teams={}, standings={}, use_neural=True)
                    for side, name in zip(("home", "away"), (h, a)):
                        match[side + "_team"] = dict(
                            id=ids.setdefault(name, -len(ids) - 1), name=name
                        )
                        prior = history[name][:10]
                        assert prior[0]["date"] < d.isoformat()
                        data["teams"][side] = dict(name=name, matches=prior)
                        t = _table_context(table, name)
                        data["standings"][side] = dict(t, matches=t["matches_played"])
                    sim = old.run_simulation(data, 10000, 42)
                    v = sim.samples["home_goals"] - sim.samples["away_goals"]
                    base = [(v > 0).mean(), (v == 0).mean(), (v < 0).mean()]
                rows.append(
                    [
                        code,
                        d.isoformat(),
                        h,
                        a,
                        n,
                        int(m is not None),
                        y,
                        *rating,
                        *raw,
                        *market,
                        *combined,
                        *base,
                    ]
                )
        for _, g, _, _, _ in games:
            game = dict(g, date=d.isoformat() + "T00:00:00+00:00")
            incorporate(
                {
                    **game,
                    "home": g["home"] + [None] * 4,
                    "away": g["away"] + [None] * 4,
                },
                history,
                table,
            )
            try:
                values = [stats(g["row"], k) for k in "HA"]
            except (KeyError, ValueError, TypeError):
                continue
            for i, s in enumerate(("home", "away")):
                row = history[g[s][0]][0]
                row.update(stats_available=True)
                for k, v in values[i].items():
                    if k == "xg":
                        continue
                    row[k] = v
                    row[k + "_against"] = values[1 - i][k]
    return rows


def compare(rows, modes):
    y = np.array([r[6] for r in rows])
    p = np.array([r[7:] for r in rows], dtype=float).reshape(len(y), 5, 3)[
        :, : len(modes)
    ]
    assert np.isfinite(p).all() and np.allclose(p.sum(2), 1)
    hits = p.argmax(2) == y[:, None]
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[date.fromisoformat(r[1]).isocalendar()[:2]].append(i)
    totals = np.array([[len(ix), *hits[ix].sum(0)] for ix in groups.values()])
    boot = totals[
        np.random.default_rng(16122026).integers(len(groups), size=(5000, len(groups)))
    ].sum(1)
    rates = boot[:, 1:] / boot[:, 0:1]
    bounds = lambda x: np.quantile(x, [0.025, 0.975]).tolist()
    return dict(
        n=len(y),
        absent=sum(1 - r[5] for r in rows),
        weeks=len(groups),
        results={k: summary(p[:, i], y) for i, k in enumerate(modes)},
        accuracy95=bounds(rates[:, 2]),
        diff95={k: bounds(rates[:, 2] - rates[:, i]) for i, k in enumerate(modes)},
        expected_max=float(p[:, 2].max(1).mean()),
        draws=int((y == 1).sum()),
    )


def main():
    assert (
        params()["primary"] == "market"
        and DEV == ["1920", "2021", "2122"]
        and TEST == ["2223"]
    )
    with ProcessPoolExecutor(4) as pool:
        rows = [r for batch in pool.map(run, RESERVE) for r in batch]
    assert len({tuple(r[:4]) for r in rows}) == len(rows)
    report = dict(
        full=compare(rows, MODES[:-1]),
        paired=compare([r for r in rows if r[4] >= 5], MODES),
        hashes={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for s in DEV + TEST
            for p in ROOT.glob(s + "_*.csv")
        },
    )
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    with OUT.with_suffix(".csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            "code date home away prior has_odds y".split()
            + [k + "_" + s for k in MODES for s in "hda"]
        )
        w.writerows(rows)


if __name__ == "__main__":
    main()
