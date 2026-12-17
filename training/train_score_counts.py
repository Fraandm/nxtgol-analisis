"""Aproximación de estadísticas cuando solo existen antecedentes de marcador."""

from pathlib import Path
import json, hashlib
import numpy as np
from sofascore import score_only
from training.train_keeper import replay, games
from training.train_score_only import fit


def main():
    rows = []
    for day, r, data, _, _, _ in replay(games()):
        for missing in (False, True):
            x = score_only.design(dict(data, standings={}) if missing else data)
            if x is None:
                continue
            y = []
            for s in ("home", "away"):
                a = r[s]
                y.append(
                    [
                        max(0, a["shots_on_target"] - a["goals_for"]),
                        max(0, a["shots"] - a["shots_on_target"]),
                        a["corners"],
                        a["fouls"],
                        a["cards"],
                    ]
                )
            rows.append((missing, day, x, y))
    p = {}
    for missing in (False, True):
        subset = [r for r in rows if r[0] == missing]
        x = np.concatenate([r[2] for r in subset])
        y = np.concatenate([r[3] for r in subset])
        ok = np.repeat([r[1] < "2025" for r in subset], 2)
        losses = {}
        for k in (10, 100, 1000, 5000):
            weights = np.column_stack([fit(x[ok], t, k) for t in y[ok].T])
            eta = x[~ok] @ weights
            losses[k] = float((np.exp(eta) - y[~ok] * eta).mean())
        best = min(losses, key=losses.get)
        model = np.column_stack([fit(x, t, best) for t in y.T])
        print(len(subset), best, losses[best])
        p["form" if missing else "table"] = dict(
            n=len(subset), coef=model.tolist(), loss=losses, k=best
        )
    raw = json.dumps(p, indent=1) + "\n"
    score_only.AUX.write_text(raw, encoding="utf8")
    print(hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    main()
