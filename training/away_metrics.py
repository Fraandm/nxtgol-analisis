"""Evaluate away wins on shared fixtures with 1X2 outcome probabilities."""

import numpy as np


def report(y, probabilities):
    """Summarize away wins for labels and columns ordered home, draw, away.

    Selections use the largest 1X2 probability, resolving ties in column
    order. Undefined precision, recall and F1 are zero. Bias is the mean
    away-win probability minus the observed away-win rate.
    """
    outcomes = np.asarray(y)
    scores = np.asarray(probabilities, dtype=float)
    if outcomes.ndim != 1 or not len(outcomes) or not np.isin(outcomes, [0, 1, 2]).all():
        raise ValueError("y must be a nonempty vector of labels 0, 1 or 2")
    if scores.shape != (len(outcomes), 3):
        raise ValueError("probabilities must have one 1X2 row per outcome")
    if not np.isfinite(scores).all() or np.any(scores < 0) or np.any(scores > 1):
        raise ValueError("probabilities must be finite and between zero and one")
    if not np.allclose(scores.sum(axis=1), 1.0, rtol=0, atol=1e-6):
        raise ValueError("each 1X2 probability row must sum to one")

    actual = outcomes == 2
    selected = scores.argmax(axis=1) == 2
    n = len(outcomes)
    support = int(actual.sum())
    selections = int(selected.sum())
    true_positives = int((actual & selected).sum())
    away_probability = scores[:, 2]
    mean_probability = float(away_probability.mean())
    observed_rate = support / n
    return {
        "n": n,
        "support": support,
        "selections": selections,
        "true_positives": true_positives,
        "precision": true_positives / selections if selections else 0.0,
        "recall": true_positives / support if support else 0.0,
        "f1": 2 * true_positives / (support + selections) if support + selections else 0.0,
        "brier": float(np.mean((away_probability - actual) ** 2)),
        "bias": mean_probability - observed_rate,
        "mean_probability": mean_probability,
        "observed_rate": observed_rate,
    }


def compare(y, baseline_probabilities, candidate_probabilities):
    """Compare matrices in identical fixture order, with candidate-minus-baseline deltas."""
    baseline = report(y, baseline_probabilities)
    candidate = report(y, candidate_probabilities)
    return {
        "baseline": baseline,
        "candidate": candidate,
        "delta": {metric: value - baseline[metric] for metric, value in candidate.items()},
    }
