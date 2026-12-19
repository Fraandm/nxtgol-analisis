"""Calibración de 1X2 por resultado en cinco intervalos de igual amplitud."""

def calibration(probabilities, outcomes):
    import numpy as np

    p = np.asarray(probabilities, dtype=float)
    if (p.shape != (len(outcomes), 3) or not len(outcomes)
            or not np.allclose(p.sum(axis=1), 1) or np.any(p < 0)):
        raise ValueError("Probabilidades inválidas")
    indices = np.asarray(outcomes)
    if indices.shape != (len(p),) or not np.isin(indices, [0, 1, 2]).all():
        raise ValueError("Resultado 1X2 inválido")
    y = np.eye(3)[indices.astype(int)]
    report = {}
    for i, key in enumerate(("home", "draw", "away")):
        bins = []
        for k in range(5):
            mask = np.minimum((p[:, i] * 5).astype(int), 4) == k
            if mask.any():
                bins.append(dict(lower=k/5, upper=(k+1)/5, n=int(mask.sum()),
                                 predicted=float(p[mask, i].mean()),
                                 observed=float(y[mask, i].mean())))
        ece = sum(b["n"] * abs(b["predicted"] - b["observed"]) for b in bins) / len(y)
        report[key] = dict(predicted=float(p[:, i].mean()), observed=float(y[:, i].mean()),
                           ece=ece, bins=bins)
    report["macro_ece"] = float(np.mean([v["ece"] for v in report.values()]))
    return report
