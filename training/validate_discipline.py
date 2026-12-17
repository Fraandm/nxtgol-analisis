"""Reserva inglesa para el efecto de seis actuaciones arbitrales como máximo."""

import csv
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path

import numpy as np
from sofascore import discipline, volume
from sofascore.international import predict
from training.train_discipline import CODES, TEST, outcome, replay_games
from training.validate_engine_holdout import release
from training.validate_volume import evaluate
from training.validate_strength_guard import summary

OUT = Path(__file__).with_name("discipline_holdout_20261217")


def run(job):
    code, year = job
    raw = discipline.PATH.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "f03ba8d2048c37738fc89df0dd60f3a05ea6efdfe3bcfe4981fd7d3c512db033"
    )
    model = json.loads(raw)
    old = release()
    rows = []
    for day, data, x, y, label in replay_games(code, year):
        sim = old.run_simulation(data, 10000, 42)
        h, a = [sim.samples[s + "_goals"] for s in volume.SIDES]
        base = [(h > a).mean(), (h == a).mean(), (h < a).mean()]
        candidate = predict(outcome(x), model["weights"])
        names = [data["teams"][s]["name"] for s in volume.SIDES]
        ref = data["referee"]
        full = discipline.forecast(x, ref, model)
        reduced = discipline.forecast(x, None, model)
        for i, k in enumerate(discipline.NAMES):
            total = sim.samples["home_" + k] + sim.samples["away_" + k]
            probs = [(total > t).mean() for t in model["lines"][k]]
            rows.append(
                [
                    code,
                    day,
                    *names,
                    k,
                    y[i],
                    ref["sample"]["matches"],
                    total.mean(),
                    *probs,
                    reduced[k]["total"],
                    *reduced[k]["over"].values(),
                    full[k]["total"],
                    *full[k]["over"].values(),
                    label,
                    *base,
                    *candidate,
                ]
            )
    return rows


def report(rows):
    first = [r for r in rows if r[4] == "fouls"]
    y = np.array([r[-7] for r in first])
    info = dict(
        n=len(first),
        with_ref=sum(r[6] >= 2 for r in first),
        v212=summary(np.array([r[-6:-3] for r in first]), y),
        strength=summary(np.array([r[-3:] for r in first]), y),
    )
    for name, index in (("v212", 7), ("no_ref", 11)):
        table = [
            [
                *r[:5],
                r[5],
                0,
                r[index],
                0,
                r[15],
                0,
                *r[index + 1 : index + 4],
                *r[16:19],
            ]
            for r in rows
        ]
        for k in discipline.NAMES:
            stats = evaluate(table, k)
            stats[name] = stats.pop("v212")
            for side in (name, "experimental"):
                del stats[side]["team_mae"]
            info[k + "_" + name] = stats
    return info


def main():
    with ProcessPoolExecutor(4) as pool:
        batches = list(
            pool.map(run, [(c, y) for c in CODES for y in TEST] + [("E0", 26)])
        )
    primary = [r for b in batches[:-1] for r in b]
    data = dict(holdout=report(primary), recent=report(batches[-1]))
    OUT.with_suffix(".json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf8"
    )
    with OUT.with_suffix(".csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "league date home away metric actual n_ref v212 o1 o2 o3 neutral n1 n2 n3 adjusted a1 a2 a3 y old_h old_d old_a new_h new_d new_a".split()
        )
        for b in batches:
            w.writerows(b)


if __name__ == "__main__":
    main()
