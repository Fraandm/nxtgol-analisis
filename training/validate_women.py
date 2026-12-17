"""Reserva completa de 2025 anterior a las pruebas de 2026."""

import json, hashlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from training.train_women import PARAMS, TEST, stream, predict, metrics
from training.validate_engine_holdout import release
from functools import lru_cache

old = lru_cache(None)(release)


def run(code):
    raw = PARAMS.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "210d34eb51ef164d48663bab04f5f7698886762d04e19dad82bb9ef6678ae1bc"
    )
    coef = json.loads(raw)
    rows = []
    for g, d, x, y in stream(code, 2025):
        if not g["date"].startswith("2025"):
            continue
        p = [
            predict(x[j], coef[k]["coef"]).tolist()
            for j, k in enumerate(("short", "long"))
        ]
        if all(v["matches"] for v in d["teams"].values()):
            sim = old().run_simulation(d, 10000, 42).samples
            z = sim["home_goals"] - sim["away_goals"]
            p.append([(z > 0).mean(), (z == 0).mean(), (z < 0).mean()])
        rows.append((g["id"], g["date"][:10], y, p))
    return rows


def evaluate(rows, paired):
    if paired:
        rows = [r for r in rows if len(r[3]) == 3]
    methods = ["short", "long"] + (["v212"] if paired else [])
    y = np.array([r[2] for r in rows])
    p = np.array([r[3][: len(methods)] for r in rows])
    hit = p.argmax(2) == y[:, None]
    result = dict(n=len(y), actual=np.bincount(y, minlength=3).tolist())
    for i, k in enumerate(methods):
        result[k] = dict(
            correct=int(hit[:, i].sum()),
            metrics=metrics(p[:, i], y).tolist(),
            draw=float(p[:, i, 1].mean()),
        )
    dates, ix = np.unique([r[1] for r in rows], return_inverse=True)
    counts = np.zeros((len(dates), len(methods) + 1))
    np.add.at(counts, ix, np.column_stack([np.ones(len(ix)), hit]))
    boot = counts[
        np.random.default_rng(1712).integers(len(dates), size=(5000, len(dates)))
    ].sum(1)
    result["delta95"] = np.quantile(
        (boot[:, 1:-1] - boot[:, [-1]]) / boot[:, :1], [0.025, 0.975], axis=0
    ).T.tolist()
    print(
        len(rows),
        [result[k]["correct"] for k in methods],
        np.round([result[k]["metrics"][0] for k in methods], 4),
    )
    return result


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        by = dict(zip(TEST, pool.map(run, TEST)))
    rows = [r for v in by.values() for r in v]
    assert len(set(r[0] for r in rows)) == len(rows)
    result = dict(
        all=evaluate(rows, False),
        paired=evaluate(rows, True),
        leagues={k: evaluate(v, True) for k, v in by.items()},
    )
    PARAMS.with_name("women_holdout_20261217.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
