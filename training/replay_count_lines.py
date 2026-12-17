"""Variación por semilla en los mismos 1.189 casos de la auditoría de volumen."""

import json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from training.train_volume import CODES, samples
from sofascore import volume, simulation as sim, count_distribution as cd


def run(code):
    rows = []
    for day, data, x, y in samples(code, "2627"):
        first = sim.run_simulation(data, 10000, 42)
        second = sim.run_simulation(data, 10000, 7)
        fixed = cd.markets(
            first.model, None, sim.OVER_UNDER_LINES, sim.TEAM_SAVE_LINES
        )[0]
        for i, key in enumerate(volume.KEYS):
            lines = sim.OVER_UNDER_LINES[key]
            samples_key = "total_" + key
            for t in lines:
                rows.append(
                    [
                        i,
                        int(y[:, i].sum() > t),
                        float((first.samples[samples_key] > t).mean()),
                        float((second.samples[samples_key] > t).mean()),
                        fixed[key][str(t)]["over"],
                    ]
                )
    return rows


def main():
    with ProcessPoolExecutor(4) as pool:
        rows = np.asarray([r for batch in pool.map(run, CODES) for r in batch])
    assert len(rows) == 1189 * 15
    report = {}
    for j, k in enumerate([*volume.KEYS, "all"]):
        subset = rows[rows[:, 0] == j] if k != "all" else rows
        p = subset[:, 2:]
        y = subset[:, 1:2]
        info = dict(
            lines=len(p),
            mc_disagreements=int(((p[:, 0] >= 0.5) != (p[:, 1] >= 0.5)).sum()),
            mean_mc_shift=float(abs(p[:, 0] - p[:, 1]).mean()),
            accuracy=((p >= 0.5) == y).mean(0).tolist(),
            brier=((p - y) ** 2).mean(0).tolist(),
        )
        report[k] = info
        print(
            k,
            info["mc_disagreements"],
            *[round(v, 6) for v in info["accuracy"] + info["brier"]],
        )
    Path(__file__).with_name("count_replay_20261217.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
