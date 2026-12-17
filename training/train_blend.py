"""Ajuste de mezclas por métrica en paneles de 2025."""

import json, os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import numpy as np
from training.collect_cups import ROOT, collect
from training.train_experimental_strength import evidence, target
from training.andes import KEYS, values, lines
from sofascore import (
    simulation,
    volume,
    experimental_strength as strength,
    goal_distribution as gd,
)

TRAIN = "usa.usl.1 per.1 chi.1 col.1 ecu.1 bra.2 mex.2 aus.1 eng.2 esp.2 fra.2 ita.2".split()
TEST = "usa.nwsl eng.w.1 esp.w.1 fra.w.1 aus.w.1".split()
PROFILES = Path(__file__).with_name("blend_20261217.json")


def run(code):
    year = 2025 if code in TRAIN else 2026
    calendar = code in (
        "usa.usl.1",
        "per.1",
        "chi.1",
        "col.1",
        "ecu.1",
        "bra.2",
        "usa.nwsl",
    )
    start = f"{year}-01" if calendar else f"{year-1}-07"
    events = []
    for yr in ([year] if calendar else [year - 1, year]):
        collect((code, yr))
        stop = f"{year+1}-01" if calendar and year == 2025 else f"{year}-07"
        events.extend(
            g
            for g in json.loads((ROOT / f"{code}_{yr}.json").read_bytes())
            if not g["extra"] and start <= g["date"] < stop
        )
    events.sort(key=lambda g: g["date"])
    assert len({e["id"] for e in events}) == len(events)
    assert all(g["league"] == code for g in events)
    rows = []
    with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
        for g, d in evidence(
            events, {code}, str(year) + "-01-01", str(year) + "-12-31", Counter()
        ):
            d["match"]["status_type"] = "notstarted"
            local = volume.local_totals(d)
            if local is None:
                continue
            s = simulation.simulate_match(d, 1000, 42)
            j = gd.joint_scores(s["model"], 1)
            inputs = strength.design(d, s["model"], j)
            if inputs is None:
                continue
            logp, x = inputs
            actual = values(g)
            totals = []
            for i, k in enumerate(KEYS):
                base = [
                    s["totals"]["mean"][k],
                    *[
                        s["probabilities"]["over_under"][k][str(l)]["over"]
                        for l in lines[i]
                    ],
                ]
                aux = [local["total"][k], *local["over"][k].values()]
                totals.append([base, aux])
            rows.append(
                [
                    g["id"],
                    g["date"][:10],
                    target(g),
                    logp.tolist(),
                    x.tolist(),
                    totals,
                    actual[:, :4].sum(0).tolist() if actual is not None else None,
                ]
            )
    print(code, len(rows), flush=True)
    return rows


def groups(codes):
    with ProcessPoolExecutor(3) as pool:
        batches = dict(zip(codes, pool.map(run, codes)))
    rows = [r for v in batches.values() for r in v]
    assert len(set(r[0] for r in rows)) == len(rows)
    return rows, {k: len(v) for k, v in batches.items()}


def arrays(rows):
    y, p, x, a = map(np.array, zip(*(r[2:6] for r in rows)))
    mask = np.array([r[6] is not None for r in rows])
    truth = np.array([r[6] for r in rows if r[6] is not None])
    return y, p, x, a[mask], truth, mask


def train():
    from training.train_experimental_strength import fit

    rows, n = groups(TRAIN)
    y, p, x, a, truth, _ = arrays(rows)
    w = fit(p, x, y, 100)
    obs = np.concatenate((truth[:, :, None], truth[:, :, None] > lines[:4]), axis=2)
    d = a[:, :, 1] - a[:, :, 0]
    error = obs - a[:, :, 0]

    def weight(j):
        z = d[:, :, j]
        return np.clip(
            (z * error[:, :, j]).sum((0, 2)) / (z * z).sum((0, 2)), 0, 1
        ).tolist()

    params = dict(
        n=n,
        weights=w.tolist(),
        means=weight(slice(0, 1)),
        probabilities=weight(slice(1, 4)),
    )
    print(params)
    PROFILES.write_text(json.dumps(params, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    train()
