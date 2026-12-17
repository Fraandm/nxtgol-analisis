"""Reserva para conteos de 2026/27. Evaluación de las 15 líneas sin selección."""

import csv
import hashlib
import json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from datetime import date
import numpy as np
from sofascore import volume
from training.train_volume import samples, CODES, fetch
from training.validate_engine_holdout import release

OUT = Path(__file__).with_name("volume_holdout_20261217")


def run(code):
    fetch(("2627", code))
    assert (
        hashlib.sha256(volume.MODEL.read_text().encode()).hexdigest()
        == "2352f9bbe2a90527be8ff3b7f4216bfbcf05e5d7a4ad9453d0b213fabf2a7967"
    )
    old = release()
    rows = []
    for d, data, x, y in samples(code, "2627"):
        sim = old.run_simulation(data, 10000, 42)
        new = volume.forecast(data)
        names = [data["teams"][s]["name"] for s in volume.SIDES]
        for i, k in enumerate(volume.KEYS):
            a, b = [sim.samples[s + "_" + k] for s in volume.SIDES]
            totals = a + b
            lines = np.array(volume.parameters()["lines"][k])
            probs = [float((totals > t).mean()) for t in lines]
            rows.append(
                [
                    code,
                    d,
                    *names,
                    k,
                    *y[:, i],
                    a.mean(),
                    b.mean(),
                    new["home"][k],
                    new["away"][k],
                    *probs,
                    *new["over"][k].values(),
                ]
            )
    return rows


def evaluate(rows, k):
    r = [row for row in rows if row[4] == k]
    arr = np.array([row[5:] for row in r])
    actual = arr[:, :2]
    y = actual.sum(1)[:, None] > volume.parameters()["lines"][k]
    report = {}
    deltas = []
    for i, name in enumerate(("v212", "experimental")):
        errors = arr[:, 2 + i * 2 : 4 + i * 2] - actual
        residual = errors.sum(1)
        p = arr[:, 6 + i * 3 : 9 + i * 3]
        hit = (p >= 0.5) == y
        brier = (p - y) ** 2
        report[name] = dict(
            team_mae=float(abs(errors).mean()),
            total_mae=float(abs(residual).mean()),
            bias=float(residual.mean()),
            variance=float(residual.var()),
            rmse=float(np.sqrt(np.mean(residual**2))),
            accuracy=float(hit.mean()),
            lines=hit.mean(0).tolist(),
            brier=float(brier.mean()),
        )
        deltas.append(
            np.stack([abs(residual), residual**2, hit.mean(1), brier.mean(1)], axis=1)
        )
    blocks = [(a[0], date.fromisoformat(a[1]).isocalendar()[:2]) for a in r]
    labels = sorted(set(blocks))
    delta = deltas[1] - deltas[0]
    parts = np.zeros((len(labels), 5))
    for group, v in zip(blocks, delta):
        parts[labels.index(group)] += [1, *v]
    boot = parts[
        np.random.default_rng(171226).integers(len(labels), size=(3000, len(labels)))
    ].sum(1)
    report["difference95"] = dict(
        zip(
            ("mae", "mse", "accuracy", "brier"),
            np.quantile(boot[:, 1:] / boot[:, 0:1], [0.025, 0.975], axis=0).T.tolist(),
        )
    )
    return report


def main():
    with ProcessPoolExecutor(4) as pool:
        rows = [r for group in pool.map(run, CODES) for r in group]
    assert len(rows) == len(set(tuple(r[:5]) for r in rows))
    report = dict(
        count=len(rows) // 5,
        leagues={c: sum(r[0] == c for r in rows) // 5 for c in CODES},
    )
    for k in volume.KEYS:
        report[k] = evaluate(rows, k)
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    with OUT.with_suffix(".csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "code day home away metric actual_h actual_a v212_h v212_a new_h new_a v212_over1 v212_over2 v212_over3 new_over1 new_over2 new_over3".split()
        )
        w.writerows(rows)
    print(report["count"], report["leagues"])


if __name__ == "__main__":
    main()
