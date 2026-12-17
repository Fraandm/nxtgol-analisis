"""Reserva de Europa League y Conference League de 2025/26."""

import json, hashlib
from pathlib import Path
import numpy as np
from training.train_continental import PARAMS, stream, CUPS, predict, metrics
from training.validate_engine_holdout import release
from training.andes import KEYS, lines
from sofascore import volume, continental, simulation


def evaluate(rows):
    out = dict(n=len(rows))
    y = np.array([r[1] for r in rows])
    p = np.array([r[2] for r in rows])
    dates, ix = np.unique([r[0] for r in rows], return_inverse=True)
    hit = p.argmax(2) == y[:, None]
    for i, key in enumerate(("stable", "candidate")):
        out[key] = dict(
            correct=int(hit[:, i].sum()),
            metrics=metrics(p[:, i], y).tolist(),
            draw=float(p[:, i, 1].mean()),
        )
    out["actual"] = np.bincount(y, minlength=3).tolist()
    sums = np.zeros((len(dates), 2))
    np.add.at(
        sums,
        ix,
        np.column_stack([np.ones(len(rows)), hit[:, 1].astype(float) - hit[:, 0]]),
    )
    boot = sums[
        np.random.default_rng(1712).integers(len(dates), size=(5000, len(dates)))
    ].sum(1)
    out["delta95"] = np.quantile(boot[:, 1] / boot[:, 0], [0.025, 0.975]).tolist()
    for i, k in enumerate(KEYS):
        a = np.array([r[3][i] for r in rows if r[3]])
        if not len(a):
            continue
        out[k] = {}
        for j, name in enumerate(("stable", "partial", "candidate")):
            z = a[:, 1 + 4 * j : 5 + 4 * j]
            err = z[:, 0] - a[:, 0]
            obs = a[:, :1] > lines[i]
            out[k][name] = [
                len(a),
                float(((z[:, 1:] >= 0.5) == obs).mean()),
                float(abs(err).mean()),
                float(err.var()),
                float(((z[:, 1:] - obs) ** 2).mean()),
            ]
    return out


def main():
    raw = PARAMS.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "da6ff79ea3f90de6d4b1df662c09bc9757c48604492b63e464473ba56fdd2310"
    )
    params = json.loads(raw)
    residual = np.array(params["errors"])
    old = release()
    rows = []
    for g, d, (x, z), y, v in stream(2025, CUPS[1:]):
        n = min(len(t["matches"]) for t in d["teams"].values())
        p = predict(x, params["coef"])
        base = p
        stats = []
        if n:
            sims = old.run_simulation(d, 10000, 42).samples
            diff = sims["home_goals"] - sims["away_goals"]
            base = [(diff > 0).mean(), (diff == 0).mean(), (diff < 0).mean()]
            local = volume.local_totals(d)
            actual, fallback = continental.forecast(d, simulation.OVER_UNDER_LINES)
            assert np.allclose(p, list(actual["winner"].values()))
            if local is None and v is not None:
                assert fallback is not None
            if v is not None:
                means = z @ params["beta"]
                for i, k in enumerate(KEYS):
                    draws = sims["total_" + k]
                    a = [draws.mean(), *[(draws > l).mean() for l in lines[i]]]
                    b = [local["total"][k], *local["over"][k].values()] if local else a
                    c = [
                        means[i],
                        *(
                            1
                            - np.searchsorted(residual[:, i], lines[i] - means[i])
                            / len(residual)
                        ),
                    ]
                    assert np.allclose(
                        c, [fallback["total"][k], *fallback["over"][k].values()]
                    )
                    stats.append([v[:, i].sum(), *a, *b, *c])
        rows.append(
            (
                g["date"][:10],
                y,
                [base, p],
                stats,
                n,
                g["league"],
                bool(n and local is None),
            )
        )
    result = dict(
        all_n=len(rows), all_correct=sum(r[2][1].argmax() == r[1] for r in rows).item()
    )
    for k, group in [
        ("fallback", [r for r in rows if r[6]]),
        ("paired", [r for r in rows if r[4]]),
        ("five", [r for r in rows if r[4] >= 5]),
        *[(c, [r for r in rows if r[4] and r[5] == c]) for c in CUPS[1:]],
    ]:
        result[k] = evaluate(group)
        print(
            k,
            len(group),
            result[k]["stable"]["correct"],
            result[k]["candidate"]["correct"],
            result[k]["delta95"],
        )
    Path(__file__).with_name("continental_holdout_20261217.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
