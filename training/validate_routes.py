"""Ensayo de la ruta completa de la vista previa ante distintas coberturas."""

import json, os
from collections import Counter
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
import numpy as np
from training.collect_cups import ROOT, collect
from training.andes import values, KEYS, lines
from training.train_experimental_strength import evidence, target
from training.validate_engine_holdout import release, metrics
from sofascore import simulation

CODES = "usa.usl.1 arg.2 aus.w.1 esp.2 fra.2 ita.2".split()
OUT = Path(__file__).with_name("routes_20261217")
from functools import lru_cache

cached_release = lru_cache(maxsize=1)(release)


def run(c):
    collect((c, 2026))
    begin = "2026-01" if c in ("usa.usl.1", "arg.2") else "2026-07"
    first = "2026-11-16" if c in ("esp.2", "fra.2", "ita.2") else "2026-07-01"
    events = sorted(
        [
            g
            for g in json.loads((ROOT / f"{c}_2026.json").read_bytes())
            if not g["extra"] and begin <= g["date"] < "2026-12-17"
        ],
        key=lambda g: g["date"],
    )
    assert len({g["id"] for g in events}) == len(events)
    old = cached_release()
    skipped = Counter()
    rows = []
    with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
        for g, d in evidence(events, {c}, first, "2026-12-16", skipped):
            d["match"].update(status_type="notstarted", id=int(g["id"]))
            ref = old.run_simulation(d, 10000, 42).samples
            delta = ref["home_goals"] - ref["away_goals"]
            v212 = [(delta > 0).mean(), (delta == 0).mean(), (delta < 0).mean()]
            summary = simulation.simulate_match(d, 1000, 42)
            current = summary["probabilities"]["winner"]
            alt = summary.get("experimental_1x2", {}).get("winner", current)
            route = (
                "strength"
                if alt is not current
                else (
                    "sparse"
                    if summary["model"]["neural"].get("attack_model")
                    == "score_only_poisson_v1"
                    else "base"
                )
            )
            p = [
                v212,
                *[[a[s] for s in ("home", "draw", "away")] for a in (current, alt)],
            ]
            count = values(g)
            totals = {}
            if count is not None:
                aux = summary.get("experimental_volume")
                for i, k in enumerate(KEYS):
                    draws = ref["total_" + k]
                    base = [
                        summary["totals"]["mean"][k],
                        *[
                            summary["probabilities"]["over_under"][k][str(t)]["over"]
                            for t in lines[i]
                        ],
                    ]
                    candidate = (
                        [aux["total"][k], *[aux["over"][k][str(t)] for t in lines[i]]]
                        if aux
                        else base
                    )
                    totals[k] = [
                        count[:, i].sum(),
                        [draws.mean(), *[(draws > t).mean() for t in lines[i]]],
                        base,
                        candidate,
                    ]
            rows.append(
                dict(
                    date=g["date"][:10],
                    id=g["id"],
                    route=route,
                    y=target(g),
                    p=p,
                    totals=totals,
                )
            )
    print(c, len(rows), skipped[c], flush=True)
    return rows, skipped[c]


def evaluate(rows):
    y = np.array([r["y"] for r in rows])
    p = np.array([r["p"] for r in rows])
    assert np.allclose(p.sum(2), 1, atol=0.0002)
    p = p / p.sum(2, keepdims=True)
    out = dict(
        n=len(rows),
        actual=np.bincount(y, minlength=3).tolist(),
        routes=dict(Counter(r["route"] for r in rows)),
    )
    for j, m in enumerate(("stable", "base", "preview")):
        out[m] = dict(
            outcome=metrics(p[:, j], y).tolist(),
            draw=float(p[:, j, 1].mean()),
            correct=int((p[:, j].argmax(1) == y).sum()),
        )
        for i, k in enumerate(KEYS):
            a = [r["totals"][k] for r in rows if k in r["totals"]]
            if not a:
                continue
            truth = np.array([r[0] for r in a])
            probs = np.array([r[j + 1] for r in a])
            err = probs[:, 0] - truth
            obs = truth[:, None] > lines[i]
            out[m][k] = [
                len(a),
                float(((probs[:, 1:] >= 0.5) == obs).mean()),
                float(abs(err).mean()),
                float(err.var()),
                float(((probs[:, 1:] - obs) ** 2).mean()),
            ]
    dates, ix = np.unique([r["date"] for r in rows], return_inverse=True)
    totals = np.zeros((len(dates), 4))
    np.add.at(
        totals, ix, np.column_stack([np.ones(len(rows)), p.argmax(2) == y[:, None]])
    )
    boot = totals[
        np.random.default_rng(1712).integers(len(dates), size=(5000, len(dates)))
    ].sum(1)
    out["delta95"] = np.quantile(
        (boot[:, 3:] - boot[:, 1:3]) / boot[:, :1], [0.025, 0.975], axis=0
    ).T.tolist()
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        results = dict(zip(CODES, pool.map(run, CODES)))
    rows = [r for group, n in results.values() for r in group]
    assert len({r["id"] for r in rows}) == len(rows)
    out = {
        c: dict(evaluate(group), skipped=n)
        for c, (group, n) in results.items()
        if group
    }
    out["all"] = evaluate(rows)
    for mode in set(r["route"] for r in rows):
        out[mode] = evaluate([r for r in rows if r["route"] == mode])
    OUT.with_suffix(".json").write_text(
        json.dumps(out, indent=2) + "\n", encoding="utf8"
    )
    for k, v in out.items():
        print(k, v["n"], [v[m]["correct"] for m in ("stable", "base", "preview")])
