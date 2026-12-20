"""Recalibración regularizada de probabilidades en orden local, empate, visitante."""

import numpy as np


_MIN_MATCHES = 60
_MIN_PER_OUTCOME = 8
_REGULARIZATION = 0.04
_IDENTITY = {"temperature": 1.0, "draw_bias": 0.0, "away_bias": 0.0}


def _probability_matrix(probabilities):
    p = np.asarray(probabilities, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError("Se requiere una matriz de probabilidades N×3")
    if not np.isfinite(p).all() or np.any(p < 0) or not np.allclose(p.sum(axis=1), 1):
        raise ValueError("Probabilidades 1X2 inválidas")
    return p


def _softmax(logits):
    exp = np.exp(logits - logits.max(axis=1, keepdims=True))
    return exp / exp.sum(axis=1, keepdims=True)


def fit(probabilities, y):
    """Ajusta parámetros JSON a resultados 0 (local), 1 (empate), 2 (visitante).

    Con menos de 60 partidos u ocho observaciones de algún resultado, aplica
    la identidad. El ajuste penaliza la desviación respecto de la identidad.
    """
    p = _probability_matrix(probabilities)
    outcomes = np.asarray(y)
    if outcomes.shape != (len(p),) or not np.isin(outcomes, [0, 1, 2]).all():
        raise ValueError("Resultados 1X2 inválidos")
    outcomes = outcomes.astype(int)
    if len(p) < _MIN_MATCHES or np.bincount(outcomes, minlength=3).min() < _MIN_PER_OUTCOME:
        return _IDENTITY.copy()

    log_p = np.log(np.maximum(p, 1e-12))
    features = np.zeros((len(p), 3, 3))
    features[:, :, 0] = log_p - log_p.mean(axis=1, keepdims=True)
    features[:, 1, 1] = 1
    features[:, 2, 2] = 1
    observed = features[np.arange(len(p)), outcomes]
    params = np.zeros(3)
    penalty = _REGULARIZATION * np.eye(3)
    for _ in range(25):
        logits = log_p + features @ params
        calibrated = _softmax(logits)
        expected = np.einsum("ni,nij->nj", calibrated, features)
        gradient = (expected - observed).mean(axis=0) + penalty @ params
        if np.linalg.norm(gradient, ord=np.inf) < 1e-7:
            break
        centered = features - expected[:, None, :]
        hessian = np.einsum("ni,nij,nik->jk", calibrated, centered, centered) / len(p)
        direction = np.linalg.solve(hessian + penalty, gradient)
        loss = _loss(logits, outcomes, params)
        for exponent in range(20):
            candidate = params - direction / 2**exponent
            if candidate[0] < -0.5 or candidate[0] > 1:
                continue
            if _loss(log_p + features @ candidate, outcomes, candidate) < loss:
                params = candidate
                break
        else:
            break

    return {
        "temperature": float(1 / (1 + params[0])),
        "draw_bias": float(params[1]),
        "away_bias": float(params[2]),
    }


def _loss(logits, outcomes, params):
    log_normalizer = np.logaddexp.reduce(logits, axis=1)
    return (log_normalizer - logits[np.arange(len(logits)), outcomes]).mean() + (
        _REGULARIZATION / 2 * (params @ params)
    )


def predict(probabilities, params):
    """Aplica el ajuste y devuelve una matriz NumPy N×3."""
    p = _probability_matrix(probabilities)
    temperature = float(params["temperature"])
    bias = np.array([0, params["draw_bias"], params["away_bias"]], dtype=float)
    if not np.isfinite(temperature) or temperature <= 0 or not np.isfinite(bias).all():
        raise ValueError("Parámetros de calibración inválidos")
    if not len(p) or (temperature == 1 and not np.any(bias)):
        return p.copy()
    return _softmax(np.log(np.maximum(p, 1e-12)) / temperature + bias)
