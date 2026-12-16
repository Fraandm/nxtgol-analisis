"""Ajuste en ligas de desarrollo y evaluación única en otra fuente posterior."""

import json
from collections import Counter

import numpy as np

from sofascore import neural
from sofascore.calibration import calibration
from training.replay_strength import DATA
from training.validate_retrained import digest
from training.validate_weight import summary


def matrix(rows):
    gaps = np.array([r["gap"] for r in rows])
    # Desplazamientos logarítmicos: empate, localía y fuerza relativa.
    x = np.zeros((len(rows), 3, 3))
    x[:, 1, 0] = 1
    x[:, 0, 1] = 1
    x[:, 2, 1] = -1
    x[:, 0, 2] = gaps
    x[:, 2, 2] = -gaps
    return x


def predict(rows, weights):
    logp = np.log(np.maximum([r["probs"] for r in rows], 1e-9))
    logits = logp + matrix(rows)[:, :, :len(weights)] @ weights
    values = np.exp(logits - logits.max(axis=1, keepdims=True))
    return values / values.sum(axis=1, keepdims=True)


def fit(rows, n):
    # Penalización fija hacia las probabilidades originales.
    x = matrix(rows)[:, :, :n]
    y = np.eye(3)[[r["outcome"] for r in rows]]
    w = np.zeros(n)
    for _ in range(30):
        p = predict(rows, w)
        centered = x - (p[:, :, None] * x).sum(axis=1, keepdims=True)
        grad = np.einsum("ij,ijk->k", p-y, x) + 10*w
        hess = np.einsum("ij,ijk,ijl->kl", p, centered, centered) + 10*np.eye(n)
        delta = np.linalg.solve(hess, grad)
        w -= delta
        if np.max(np.abs(delta)) < 1e-10:
            return w
    raise ValueError("El ajuste no convergió")


def diagnostic(rows):
    def avg(key):
        return float(np.mean([r[key] for r in rows]))
    return dict(count=len(rows), leagues=dict(Counter(r["code"] for r in rows)),
                first=min(r["day"] for r in rows), last=max(r["day"] for r in rows),
                draw=float(np.mean([r["probs"][1] for r in rows])),
                observed_draw=float(np.mean([r["outcome"]==1 for r in rows])),
                zero=avg("zero"), observed_zero=avg("actual_zero"),
                independent_draw=avg("independent"), goals=avg("mean_goals"),
                observed_goals=avg("actual_goals"))


def evaluate(train, test):
    if (max(r["day"] for r in train) >= min(r["day"] for r in test)
            or {r["code"] for r in train} & {r["code"] for r in test}):
        raise ValueError("Reserva solapada")
    outcomes = [r["outcome"] for r in test]
    y = np.eye(3)[outcomes]
    report = dict(development=diagnostic(train), reserve=diagnostic(test),
                  metrics=["Brier", "log loss"], variants={})
    losses = []
    variants = ("base", "draw", "draw_home", "draw_home_elo")
    for n, name in enumerate(variants):
        w = fit(train,n) if n else np.zeros(0)
        p = predict(test, w)
        scores = np.column_stack((((p-y)**2).sum(axis=1), -(y*np.log(p)).sum(axis=1)))
        losses.append(scores)
        entry = dict(weights=w.tolist(), mean=scores.mean(axis=0).tolist(),
                     calibration=calibration(p, outcomes))
        for i in sorted({0, n - 1}) if n else ():
            entry["vs_" + variants[i]] = summary([
                (r["code"],r["day"],[losses[i][j],scores[j]]) for j,r in enumerate(test)])
        report["variants"][name] = entry
    return report


def main():
    paths = [DATA/(split+".json") for split in ("fit","test")]
    payloads = [json.loads(path.read_text()) for path in paths]
    if any(p["model"] != digest(neural.MODEL_PATH) for p in payloads):
        raise ValueError("Cambió el modelo publicado")
    report = evaluate(*(p["rows"] for p in payloads))
    report["sha256"] = {p.name:digest(p) for p in paths+[neural.MODEL_PATH]}
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
