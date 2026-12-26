"""Paired historical development replay. No model export or prospective data."""
import json
from collections import defaultdict

import numpy as np

from sofascore.paired_metrics import _accuracy_interval
from training import strength_specialist as two_stage
from training.train_ensemble import ROOT, adapt, e, fit_blend, metrics, specialist


BOUNDARIES = ("2025-01-01", "2025-05-01", "2025-09-01", "2025-12-07", "2026-11-08")


def split(days, start):
    prior = days[days < start]
    if not len(prior) or np.any(np.diff(days) < 0):
        raise ValueError("Historial ausente o desordenado")
    first, second = prior[int(.7*len(prior))], prior[int(.88*len(prior))]
    masks = (days < first, (days >= first) & (days < second),
             (days >= second) & (days < start), days >= start)
    if not all(mask.any() for mask in masks):
        raise ValueError("Intervalo cronológico vacío")
    return masks


def evaluate_fold(rows, start):
    days, leagues, features, y = map(np.asarray, zip(*rows))
    x = features.astype(float, copy=True)
    # Historical lineups lack an observed-at timestamp. Mask in both arms.
    x[:, 19:22] = 0
    train, tune, calibration, test = split(days, start)
    model, raw = fit_blend(x, y, leagues, train, tune)
    control, _ = adapt(model, raw, x, y, leagues, tune, calibration, days)
    params = two_stage.fit(x[train], y[train])
    extra = two_stage.predict(x, params)
    extended = np.concatenate((raw, extra[:, None, :]), axis=1)
    # Re-estimate all mixture weights, with the same regional sample minimum.
    challenger = {"global": specialist(extended[tune], y[tune]), "leagues": {}}
    for league in model["leagues"]:
        selected = tune & (leagues == league)
        challenger["leagues"][league] = specialist(
            extended[selected], y[selected], challenger["global"])
    adjusted, later = adapt(challenger, extended, x, y, leagues, tune, calibration, days)
    # The later confidence days were excluded from both probability fits.
    params = two_stage.draw_calibration(adjusted[later], y[later])
    calibrated = two_stage.calibrate_draw(adjusted[test], params)
    return days[test], leagues[test], y[test], control[test], adjusted[test], calibrated


def draw_profile(y, p):
    """Separate calibration from the argmax decision without picking a cutoff."""
    groups = {}
    for lower, upper in ((0., .2), (.2, .25), (.25, .3), (.3, .35), (.35, 1.01)):
        mask = (p[:, 1] >= lower) & (p[:, 1] < upper)
        if mask.any():
            groups[str(lower)] = dict(n=int(mask.sum()), expected=float(p[mask,1].mean()),
                                      observed=float((y[mask] == 1).mean()))
    return dict(actual=int((y == 1).sum()), expected=float(p[:,1].sum()),
                maximum=float(p[:,1].max()), bands=groups)


def paired(days, y, control, adjusted):
    result = {}
    for name, p in (("control", control), ("challenger", adjusted)):
        picks = p.argmax(axis=1)
        result[name] = dict(**metrics(p, y), draws=draw_profile(y, p),
                            draws_selected=int((picks == 1).sum()),
                            draws_correct=int(((picks == 1) & (y == 1)).sum()))
    delta = (adjusted.argmax(1) == y).astype(int) - (control.argmax(1) == y).astype(int)
    blocks = defaultdict(list)
    for day, change in zip(days, delta):
        blocks[int(day)].append(int(change))
    result.update(gained=int((delta == 1).sum()), lost=int((delta == -1).sum()),
                  accuracy_delta_ci95=_accuracy_interval(blocks, len(y)))
    return result


def evaluate(folder):
    from training.train_ensemble import load_rows
    blocks, folds = [], []
    for first, stop in zip(BOUNDARIES, BOUNDARIES[1:]):
        start = e.day(first)
        rows, *_ = load_rows(folder, freeze_from=start, through=e.day(stop)-1)
        data = evaluate_fold(rows, start)
        days, _, y, base, adjusted, calibrated = data
        folds.append(dict(start=first, stop_exclusive=stop,
                          recalibrated=paired(days, y, base, calibrated),
                          **paired(days, y, base, adjusted)))
        if stop != BOUNDARIES[-1]:
            blocks.append(data)
    days, leagues, y, base, adjusted, calibrated = [np.concatenate(parts) for parts in zip(*blocks)]
    by_league = {}
    for league in sorted(set(leagues)):
        mask = leagues == league
        by_league[str(league)] = paired(days[mask], y[mask], base[mask], adjusted[mask])
    return dict(development_only=True, lineups=False, historical=folds.pop(), folds=folds,
                pooled=paired(days, y, base, adjusted), by_league=by_league,
                recalibrated=paired(days, y, base, calibrated))


if __name__ == "__main__":
    print(json.dumps(evaluate(ROOT / "data"), indent=2, allow_nan=False))
