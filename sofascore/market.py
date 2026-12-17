"""Calibración 1X2 con cuotas medias anteriores al cierre, sin margen."""

import numpy as np


def implied(prices):
    odds = np.asarray(prices, dtype=float)
    if odds.ndim != 1 or not np.isfinite(odds).all() or (odds <= 1).any():
        raise ValueError("Se necesitan cuotas decimales mayores que uno.")
    raw = 1 / odds
    return raw / raw.sum()


def signals(prices, totals=None):
    if len(prices) != 3 or (totals is not None and len(totals) != 2):
        raise ValueError("Mercado incompleto")
    base = implied(prices)
    total = 0 if totals is None else implied(totals)[0] - 0.5
    logp = np.log(base)
    gap = (logp[0] - logp[2]) / 2
    draw = logp[1] - (logp[0] + logp[2]) / 2
    x = np.zeros((3, 8))
    x[0, :3] = [1, gap, np.tanh(gap)]
    x[2] = -x[0]
    x[1, 3:] = [1, draw, abs(gap), total, float(totals is None)]
    return logp, x


def predict(logp, x, weights):
    logits = logp + x @ np.asarray(weights)
    p = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return p / p.sum(axis=-1, keepdims=True)
