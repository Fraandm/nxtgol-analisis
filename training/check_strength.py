"""Paired development replay. Never write models or consume new fixtures."""
import json
from datetime import date

import numpy as np

from training.train_ensemble import ROOT, e, fit_blend, load_rows, metrics, predict


def evaluate(folder):
    # The last block has already been used in previous experiments.
    boundaries = ["2025-01-01", "2025-05-01", "2025-09-01", "2025-12-07", "2026-11-08"]
    folds = []
    pooled = {"original": [], "strength": []}
    targets = []
    for first, stop in zip(boundaries, boundaries[1:]):
        start = e.day(first)
        rows, _, _, _ = load_rows(folder, freeze_from=start, through=e.day(stop)-1)
        days, leagues, x, y = map(np.asarray, zip(*rows))
        test = days >= start
        development = first < "2025-12-07"
        # Match the exported candidate's calibration holdback on the final block.
        prior = days[~test]
        split = prior[int(len(prior) * (.8 if development else .7))]
        train = days < split
        tune = (~train) & (~test)
        if not development:
            tune &= days < prior[int(len(prior) * .88)]
        if not test.any() or not tune.any():
            raise ValueError("Insufficient historical coverage")
        result = dict(first=first, last=date.fromordinal(int(days.max())).isoformat())
        if development:
            targets.append(y[test])
        for name, features in (("original", x[:, :25]), ("strength", x)):
            model, _ = fit_blend(features, y, leagues, train, tune)
            p = predict(model, features[test], leagues[test])
            result[name] = metrics(p, y[test])
            if development:
                pooled[name].append(p)
        folds.append(result)
    return dict(historical=folds.pop(), folds=folds, pooled={key: metrics(np.vstack(values), np.concatenate(targets))
                                    for key, values in pooled.items()})


if __name__ == "__main__":
    print(json.dumps(evaluate(ROOT/"data"), indent=2, allow_nan=False))
