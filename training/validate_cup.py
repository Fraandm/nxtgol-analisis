"""Evaluación 1X2 de copas FA y EFL."""

from pathlib import Path
import json, hashlib
import numpy as np
from training.train_cup import replay, cup, metrics, release


def evaluate(rows):
    y, dates, probs = zip(*rows)
    y = np.array(y)
    p = np.array(probs)
    assert np.allclose(p.sum(2), 1)
    result = dict(n=len(y), real=np.bincount(y, minlength=3).tolist())
    hit = p.argmax(2) == y[:, None]
    for j, name in enumerate(("v212", "tier", "cup")):
        if name == "tier":
            result[name] = dict(correct=int(hit[:, j].sum()))
            continue
        result[name] = dict(
            correct=int(hit[:, j].sum()),
            metrics=metrics(p[:, j], y).tolist(),
            draw=float(p[:, j, 1].mean()),
        )
    days, ix = np.unique(dates, return_inverse=True)
    totals = np.zeros((len(days), 4))
    np.add.at(totals, ix, np.column_stack((np.ones(len(ix)), hit)))
    boot = totals[
        np.random.default_rng(1712).integers(len(days), size=(5000, len(days)))
    ].sum(1)
    result["delta95"] = np.quantile(
        (boot[:, 3:] - boot[:, 1:3]) / boot[:, :1], [0.025, 0.975], axis=0
    ).T.tolist()
    return result


def main():
    raw = cup.PARAMS.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "8a1dd8e8494a6c7892c8934cf69247abc751f71638d95559ec2400687b416a2f"
    )
    weights = json.loads(raw)["weights"]
    old = release()
    series = {k: [] for k in ("all", "cross", "same", "eng.fa", "eng.league_cup")}
    count = 0
    full = []
    for g, d, f, y in replay(2026):
        if not "2024" <= g["date"] < "2026-07":
            continue
        count += 1
        if not all(t["matches"] for t in d["teams"].values()):
            assert f is None
            continue
        sim = old.run_simulation(d, 10000, 42).samples
        diff = sim["home_goals"] - sim["away_goals"]
        base = [(diff > 0).mean(), (diff == 0).mean(), (diff < 0).mean()]
        if f is None:
            full.append((y, g["date"][:10], [base, base, base]))
            continue
        x, h, v = f
        p = cup.predict(0, x, weights)
        assert np.allclose(p, list(cup.forecast(d)["winner"].values()))
        tier = np.eye(3)[0 if h <= v else 2]
        full.append((y, g["date"][:10], [base, tier, p]))
        for k in ("all", "same" if h == v else "cross", g["league"]):
            series[k].append((y, g["date"][:10], [base, tier, p]))
    result = {k: evaluate(r) for k, r in series.items()}
    for k, r in result.items():
        print(
            k,
            r["n"],
            [r[m]["correct"] for m in ["v212", "tier", "cup"]],
            np.round(r["cup"]["metrics"], 4),
            np.round(r["delta95"], 3),
        )
    result["available"] = count
    result["with_fallback"] = evaluate(full)
    Path(__file__).with_name("cup_20261217.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
