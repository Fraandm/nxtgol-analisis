"""Contextual mixture weights anchored to the existing ensemble specialists."""

from collections import Counter

import numpy as np

from .ensemble import softmax


def _context(x, lineup_available):
    # The 28-column ensemble format encodes unavailable lineups as three zeros.
    if lineup_available is None:
        lineup_available = np.any(x[:, 19:22] != 0, axis=1)
    return np.column_stack((
        np.minimum(x[:, 8], x[:, 17]) / 10,
        lineup_available,
        np.clip(x[:, 18] / 400, -1, 1),
        np.clip(np.abs(x[:, 18]) / 400, 0, 1),
        np.minimum(x[:, 5], x[:, 14]) / 14,
        (x[:, 5] - x[:, 14]) / 14,
        np.clip((x[:, 6] + x[:, 15]) / 8, 0, 1),
        np.clip(x[:, 27], -1, 1),
    ))


def _prior(leagues, model, size):
    specialists = model.get("leagues", {})
    return np.asarray([
        specialists.get(league, model["global"])["weights"] for league in leagues
    ], dtype=float).reshape(-1, size)


def fit(raw, x, leagues, y, model, *, lineup_available=None):
    """Fit regularized log-loss mixture offsets on held-out component forecasts."""
    raw, x, y = map(np.asarray, (raw, x, y))
    leagues = tuple(map(str, leagues))
    context = _context(x, lineup_available)
    center = context.mean(axis=0) if len(context) else np.zeros(context.shape[1])
    context -= center
    counts = Counter(leagues)
    league_keys = sorted(league for league, count in counts.items() if count >= 20)
    league_index = {league: index + 1 for index, league in enumerate(league_keys)}
    indices = np.array([league_index.get(league, 0) for league in leagues], dtype=int)
    coefficients = np.zeros((context.shape[1], raw.shape[1]))
    offsets = np.zeros((len(league_keys) + 1, raw.shape[1]))
    if len(y):
        log_prior = np.log(np.maximum(_prior(leagues, model, raw.shape[1]), 1e-12))
        observed = raw[np.arange(len(y)), :, y]
        for _ in range(240):
            weights = softmax(log_prior + context @ coefficients + offsets[indices])
            mixture = np.maximum((weights * observed).sum(axis=1, keepdims=True), 1e-12)
            gradient = weights * (1 - observed / mixture)
            league_gradient = np.zeros_like(offsets)
            np.add.at(league_gradient, indices, gradient)
            coefficients -= 2 * (context.T @ gradient / len(y) + .004 * coefficients)
            offsets[1:] -= 2 * (league_gradient[1:] / len(y) + .02 * offsets[1:])
    return dict(center=center.tolist(), coefficients=coefficients.tolist(),
                league_offsets={league: offsets[index].tolist()
                                for league, index in league_index.items()})


def predict(raw, x, leagues, model, *, lineup_available=None):
    """Return an uncalibrated row-normalized 1X2 mixture."""
    raw, x = map(np.asarray, (raw, x))
    leagues = tuple(map(str, leagues))
    prior = _prior(leagues, model, raw.shape[1])
    params = model.get("adaptive")
    weights = prior
    if params and len(raw):
        context = _context(x, lineup_available) - params["center"]
        offsets = params["league_offsets"]
        defaults = np.zeros(raw.shape[1])
        logits = np.log(np.maximum(prior, 1e-12)) + context @ params["coefficients"]
        logits += np.asarray([offsets.get(league, defaults) for league in leagues])
        weights = softmax(logits)
    prediction = (weights[:, :, None] * raw).sum(axis=1)
    return prediction / prediction.sum(axis=1, keepdims=True)
