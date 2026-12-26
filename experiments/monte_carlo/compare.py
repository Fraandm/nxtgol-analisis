"""Synthetic-only comparison. Run with python -m experiments.monte_carlo.compare."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np

from sofascore import simulation
from .checks import compare

LAB = Path(__file__).resolve().parent
EXE = LAB / "target" / "release" / ("nxtgol-mc-lab.exe" if sys.platform == "win32" else "nxtgol-mc-lab")
FIELDS = ("shots", "shots_on_target", "goals", "corners", "cards", "fouls", "saves")


def fixture(poisson, minute, count, seed):
    home = dict(shots=15., target=.43, conversion=.31, corners=6., cards=1.8,
                fouls=12., dispersion=[8., 6., 5., 11.], observed=[0]*7)
    away = dict(shots=10., target=.34, conversion=.26, corners=4., cards=2.5,
                fouls=15., dispersion=[7., 4., 3., 10.], observed=[0]*7)
    if minute:
        home["observed"] = [10, 4, 1, 3, 2, 9, 1]
        away["observed"] = [6, 3, 2, 2, 1, 8, 3]
    return dict(home=home, away=away, remaining=1-minute/90, poisson=poisson,
                count=count, seed=seed, workers=3)


def reference(config, minute):
    model = {"neural": {"attack_model": "basic_poisson_v1" if config["poisson"] else ""}}
    actual = dict(status="live", minute=minute, score="1-2")
    for side in ("home", "away"):
        t = config[side]
        actual[side] = dict(zip(FIELDS, t["observed"]))
        model[side] = dict(shots=t["shots"], shots_on_target_p=t["target"],
                           conversion=t["conversion"], cards=t["cards"], corners=t["corners"],
                           fouls=t["fouls"], dispersion=dict(zip(
                               ("shots", "corners", "cards", "fouls"), t["dispersion"])))
    # This process owns only a synthetic model. No training, network or storage.
    with patch.object(simulation, "build_model", return_value=model):
        result = simulation.run_simulation({"actual": actual if minute else None},
                                           iterations=config["count"], seed=config["seed"])
    rows = np.column_stack([result.samples[f"{s}_{k}"] for s in ("home","away","total") for k in FIELDS])
    return rows.astype(np.uint32), result.elapsed_seconds * 1000


def native(config):
    start = time.perf_counter()
    proc = subprocess.run([EXE], input=json.dumps(config).encode(), capture_output=True,
                          check=True, timeout=60)
    wall = (time.perf_counter() - start) * 1000
    rows = np.frombuffer(proc.stdout, dtype="<u4").reshape(config["count"], 21)
    return rows, int(proc.stderr)/1e6, wall


def invariants(rows, config):
    data = rows.astype(np.int64)
    np.testing.assert_array_equal(data[:, :7] + data[:, 7:14], data[:, 14:])
    for start, rival, side, other in ((0,7,"home","away"), (7,0,"away","home")):
        future = data[:, start:start+7] - config[side]["observed"]
        if np.any(future < 0) or np.any(future[:, 0] < future[:, 1]) or np.any(future[:, 1] < future[:, 2]):
            raise AssertionError("Conteos incoherentes")
        saves = data[:, rival+6] - config[other]["observed"][6]
        np.testing.assert_array_equal(saves, future[:, 1] - future[:, 2])
        if config["remaining"] == 0:
            np.testing.assert_array_equal(future, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=50000)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not 50000 <= args.count <= 500000:
        parser.error("Usa entre 50000 y 500000 iteraciones")
    report = {}
    for mode in (False, True):
        for minute in (0, 60, 90):
            cfg = fixture(mode, minute, args.count, 1200 + 100*mode + minute)
            a, py = reference(cfg, minute)
            b, rs, wall = native(cfg)
            invariants(a, cfg)
            invariants(b, cfg)
            np.testing.assert_array_equal(b, native(dict(cfg, workers=1))[0])
            key = ("poisson" if mode else "beta") + f"-{minute}"
            metrics = compare(a, b, families=6)
            report[key] = metrics
            if not args.json:
                print(key, metrics["failures"] or "OK")
            if minute == 0:
                times = [(py, rs, wall, native(dict(cfg, workers=1))[1])]
                for _ in range(6):
                    times.append((reference(cfg,minute)[1], *native(cfg)[1:], native(dict(cfg, workers=1))[1]))
                medians = [round(statistics.median(x), 2) for x in zip(*times)]
                metrics["ms"] = dict(zip(("numpy","rust","rust_con_proceso","rust_1_hilo"),medians))
                if not args.json:
                    print(metrics["ms"])
    if args.json:
        print(json.dumps(report, allow_nan=False))
    return int(any(item["failures"] for item in report.values()))


if __name__ == "__main__":
    sys.exit(main())
