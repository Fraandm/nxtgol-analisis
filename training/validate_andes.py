"""Comparar modelos congelados con 2.1.2 en los mismos eventos."""

import hashlib, json
from collections import Counter
import numpy as np
from training.andes import CODES, ROOT, panel, forecast, OUT, KEYS, lines
from training.train_experimental_strength import evidence, target
from training.validate_engine_holdout import release, metrics


def run():
    source = ROOT / "params.npz"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert digest == "9ab7b3462925bf0307d3d83a2c1b21ded8f992f388c18f7a03d6d7176c6ec9a6"
    params = np.load(source)
    old = release()
    data = []
    report = dict(sha256=digest, leagues={})
    for c in CODES:
        events = json.loads((ROOT / (c + ".json")).read_bytes())
        assert all(
            g["league"] == c and "2026-01" <= g["date"][:7] <= "2026-06" for g in events
        )
        lookup = {
            g["id"]: d
            for g, d in evidence(events, {c}, "2026-01-01", "2026-06-30", Counter())
        }
        rows = list(panel(events))
        report["leagues"][c] = [
            len(events),
            len(rows),
            sum(y is not None for _, _, y in rows),
        ]
        for g, x, y in rows:
            d = lookup[g["id"]]
            samples = old.run_simulation(d, 10000, 42).samples
            delta = samples["home_goals"] - samples["away_goals"]
            counts = np.stack([samples["total_" + k] for k in KEYS])
            p = np.array([(delta > 0).mean(), (delta == 0).mean(), (delta < 0).mean()])
            data.append(
                (
                    g,
                    x,
                    y,
                    p,
                    counts.mean(1),
                    (counts[:, :, None] > lines[:4, None, :]).mean(1),
                )
            )
    assert len({g["id"] for g, *_ in data}) == len(data)
    print(report)
    mask = np.array([r[2] is not None for r in data])
    labels = np.array([target(r[0]) for r in data])
    truth = np.array([r[2][:, :4].sum(0) for r in data if r[2] is not None])
    binary = truth[:, :, None] > lines[:4]
    predictions = {"v212": tuple(np.stack([r[k] for r in data]) for k in range(3, 6))}
    for m, name in enumerate(["local", "league", "opponent"]):
        predictions[name] = forecast(
            np.stack([r[1][m] for r in data]), [params[f"p{m}_{j}"] for j in range(5)]
        )
    report["actual"] = np.bincount(labels).tolist()
    hits = {}
    for name, (p, mean, over) in predictions.items():
        assert np.allclose(p.sum(1), 1) and np.isfinite(mean).all()
        err = mean[mask] - truth
        hit = (over[mask] >= 0.5) == binary
        results = dict(outcome=metrics(p, labels).tolist(), draw=float(p[:, 1].mean()))
        for i, k in enumerate(KEYS):
            results[k] = [
                float(hit[:, i].mean()),
                float(abs(err[:, i]).mean()),
                float(err[:, i].var()),
                float(((over[mask][:, i] - binary[:, i]) ** 2).mean()),
            ]
        report[name] = results
        print(
            name,
            np.round(results["outcome"], 4),
            np.round([results[k][0] for k in KEYS], 4),
        )
        hits[name] = np.zeros((len(data), 5))
        hits[name][:, 0] = p.argmax(1) == labels
        hits[name][mask, 1:] = hit.mean(2)
    dates, ind = np.unique([r[0]["date"][:10] for r in data], return_inverse=True)
    rng = np.random.default_rng(20261217)
    index = rng.integers(len(dates), size=(5000, len(dates)))
    for a, b in [
        ("league", "local"),
        ("opponent", "league"),
        ("league", "v212"),
        ("opponent", "v212"),
        ("local", "v212"),
    ]:
        counts = np.zeros((len(dates), 7))
        np.add.at(
            counts, ind, np.column_stack((np.ones(len(data)), mask, hits[a] - hits[b]))
        )
        boot = counts[index].sum(1)
        report[a + "_minus_" + b] = np.quantile(
            boot[:, 2:] / boot[:, [0, 1, 1, 1, 1]], [0.025, 0.975], axis=0
        ).T.tolist()
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    run()
