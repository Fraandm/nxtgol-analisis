"""Development-only two-stage strength model for ensemble 1X2 features."""

import inspect

import numpy as np

from sofascore.ensemble import contrasts


def _design(x):
    x = np.atleast_2d(np.asarray(x, dtype=float))
    if x.ndim != 2 or x.shape[1] != 28 or not np.isfinite(x).all():
        raise ValueError("Expected finite ensemble features with shape (n, 28)")

    home, away = x[:, :9], x[:, 9:18]
    home_goals = .555 * (home[:, 0] + away[:, 1])
    away_goals = .445 * (away[:, 0] + home[:, 1])
    goal_gap = home_goals - away_goals
    elo_gap = (x[:, 18] + 55) / 100
    knockout = x[:, 22]
    stakes_gap = x[:, 23] - x[:, 24]
    strength = contrasts(x)
    draw = np.column_stack((
        np.abs(goal_gap), home_goals + away_goals, np.abs(elo_gap),
        np.abs(strength[:, [1, 2, 5, 6, 7]]),
        (home[:, 2] + home[:, 3] + away[:, 2] + away[:, 3]) / 4,
        (home[:, 5] + away[:, 5]) / 2,
        home[:, 6] + away[:, 6], home[:, 7] + away[:, 7],
        home[:, 8] + away[:, 8], x[:, 20] + x[:, 21],
        knockout, np.abs(stakes_gap), x[:, 23] + x[:, 24],
        x[:, 25] + x[:, 26],
    ))
    winner = np.column_stack((
        strength, goal_gap, home[:, 6:9] - away[:, 6:9],
        stakes_gap, knockout, elo_gap * knockout,
    ))
    return draw, winner


def _fit_binary(x, y, regression):
    if np.unique(y).size < 2:
        # Use a smoothed intercept for folds without both outcomes.
        positives = y.sum()
        log_odds = np.log((positives + .5) / (len(y) - positives + .5))
        return dict(weights=[0.] * x.shape[1], intercept=float(log_odds))

    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1
    model = regression.fit((x - mean) / scale, y)
    weights = model.coef_[0] / scale
    return dict(weights=weights.tolist(), intercept=float(model.intercept_[0] - mean @ weights))


def fit(x, y):
    """Fit on chronological training rows with labels 0=home, 1=draw, 2=away."""
    from sklearn.linear_model import LogisticRegression

    draw, winner = _design(x)
    y = np.asarray(y)
    if y.shape != (len(draw),) or not len(y) or not np.isin(y, [0, 1, 2]).all():
        raise ValueError("Expected one 1X2 label per training row")

    penalty = {"alpha": 10.} if "alpha" in inspect.signature(LogisticRegression).parameters else {"C": .1}
    decisive = y != 1
    return dict(
        draw=_fit_binary(draw, ~decisive, LogisticRegression(**penalty, max_iter=500)),
        away=_fit_binary(winner[decisive], y[decisive] == 2,
                         LogisticRegression(**penalty, max_iter=500)),
    )


def _probability(x, params):
    log_odds = x @ params["weights"] + params["intercept"]
    return np.exp(-np.logaddexp(0, -log_odds))


def predict(x, params):
    """Return probabilities in ensemble order (home, draw, away)."""
    draw, winner = _design(x)
    drawn = _probability(draw, params["draw"])
    away_if_decisive = _probability(winner, params["away"])
    decisive = 1 - drawn
    return np.column_stack((decisive * (1 - away_if_decisive), drawn,
                            decisive * away_if_decisive))


def draw_calibration(p, y):
    """Fit a draw-only intercept and slope, shrinking towards identity."""
    draw = np.clip(p[:, 1], 1e-9, 1 - 1e-9)
    if len(draw) < 100 or np.unique(y == 1).size < 2:
        return dict(center=0., shift=0., slope=1.)
    logits = np.log(draw / (1 - draw))
    center = logits.mean()
    design = np.column_stack((np.ones(len(draw)), logits - center))
    prior = np.diag([50., 8.])
    beta = np.zeros(2)
    for _ in range(20):
        expected = np.exp(-np.logaddexp(0, -(logits + design @ beta)))
        gradient = design.T @ (expected - (y == 1)) + prior @ beta
        hessian = (design.T * (expected * (1 - expected))) @ design + prior
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.max(abs(step)) < 1e-9:
            break
    return dict(center=float(center), shift=float(beta[0]), slope=float(max(0., 1 + beta[1])))


def calibrate_draw(p, params):
    """Retain relative home/away odds and alter only draw odds."""
    if params["slope"] == 1 and params["shift"] == 0:
        return p.copy()
    draw = np.clip(p[:, 1], 1e-9, 1 - 1e-9)
    delta = params["shift"] + (params["slope"] - 1) * (
        np.log(draw / (1 - draw)) - params["center"])
    result = p.copy()
    result[:, 1] *= np.exp(np.clip(delta, -.4, .4))
    return result / result.sum(axis=1, keepdims=True)
