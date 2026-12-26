"""Offline contextual 1X2 challenger. Never imported by the capture jobs."""
import argparse
from contextlib import closing
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time

import numpy as np

from sofascore import ensemble
from training import prospective
from training.context_features import features
from training.train_ensemble import metrics


def _matrix(contexts):
    names = list(features({}))
    matrix = np.array([[row[name] for name in names] for row in map(features, contexts)])
    if not np.isfinite(matrix).all() or np.any(abs(matrix) > 1):
        raise ValueError("Contexto fuera de rango")
    return names, matrix


def _adjust(base, x, weights):
    # The reference carries the league's baseline, form and home advantage.
    # Keep unsupported fixtures exactly unchanged, including ties.
    logits = x @ weights
    scale = np.maximum(1., np.max(abs(logits), axis=1, keepdims=True) / .25)
    adjusted = base * np.exp(logits / scale)
    adjusted /= adjusted.sum(axis=1, keepdims=True)
    return np.where(np.any(x, axis=1, keepdims=True), adjusted, base)


def fit(base, contexts, outcomes):
    """Regularized multinomial residual with fixed reference log probabilities."""
    names, x = _matrix(contexts)
    weights = np.zeros((len(names), 3))
    y = np.eye(3)[outcomes]
    # Bound the gradient step by the softmax Hessian and shrink sparse signals.
    penalty = 40.
    step = 1 / (.5 * np.linalg.norm(x, ord=2)**2 + penalty)
    for _ in range(300):
        logits = x @ weights
        p = base * np.exp(logits - logits.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        delta = step * (x.T @ (p - y) + penalty * weights)
        weights -= delta
        if np.max(abs(delta)) < 1e-9:
            break
    return dict(names=names, weights=weights.tolist())


def predict(base, contexts, fitted):
    names, x = _matrix(contexts)
    if fitted["names"] != names:
        raise ValueError("Variables de contexto incompatibles")
    return _adjust(base, x, np.asarray(fitted["weights"]))


def closed_samples(db):
    # Check the immutable learning manifest before accessing any outcome.
    row = db.execute("SELECT manifest FROM learning WHERE id=1").fetchone()
    if not row:
        raise ValueError("Reserva abierta. Aprendizaje desactivado")
    audit = json.loads(row[0])
    end = date.fromisoformat(audit["until"])
    cutoff = (end - date(1970, 1, 1)).days * 86400 + 86400
    if not cutoff <= audit["closed"] <= time.time():
        raise ValueError("Cierre UTC inválido")
    digest, ref, blob = db.execute("SELECT digest,baseline,model FROM protocol").fetchone()
    if (digest != audit["parent"] or ref != prospective.REF
            or hashlib.sha256(blob).hexdigest() != digest
            or db.execute("SELECT digest FROM runtime").fetchone() != (prospective.inference_digest(),)):
        raise ValueError("Modelo o inferencia distintos de la reserva")
    used = set(audit["used"])
    if (len(used) != audit["training_count"] or len(used) != len(audit["used"])
            or not used.issubset(audit["cohort"]) or used.intersection(audit["excluded"])):
        raise ValueError("Manifiesto de aprendizaje inconsistente")
    cohort = db.execute("""
        SELECT f.id,p.base IS NOT NULL AND p.candidate IS NOT NULL,r.id IS NOT NULL
        FROM fixtures f LEFT JOIN predictions p ON p.id=f.id
            AND f.registered<=p.created AND p.created<f.kickoff
        LEFT JOIN results r ON r.id=f.id
        WHERE f.kickoff<? AND NOT EXISTS(SELECT 1 FROM voided WHERE id=f.id)
        ORDER BY f.kickoff,f.id""", (cutoff,)).fetchall()
    paired = sum(r[1] for r in cohort)
    if ([r[0] for r in cohort] != audit["cohort"] or any(not r[2] for r in cohort)
            or paired < 500 or len(used) < .95 * paired):
        raise ValueError("Se requieren 500 pares cerrados y un 95 % de contexto inicial")
    rows = []
    for event, kickoff, league, verified, initial, late, original, home, away in db.execute("""
        SELECT f.id,f.kickoff,f.league,v.observed,i.payload,l.payload,p.candidate,r.home,r.away
        FROM fixtures f JOIN predictions p USING(id) JOIN results r USING(id)
        JOIN verified_at v USING(id) JOIN prematch_context i USING(id)
        LEFT JOIN prematch_context l ON l.id=f.id AND l.phase='late'
            AND l.observed>p.created AND f.kickoff-l.observed BETWEEN 300 AND 4500
        WHERE i.phase='initial' AND i.observed=p.created AND f.registered<=p.created
            AND p.created<f.kickoff AND f.kickoff<? AND f.kickoff<v.observed AND v.observed<=?
            AND p.base IS NOT NULL AND p.candidate IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM voided WHERE id=f.id)
        ORDER BY f.kickoff,f.id""", (cutoff, audit["closed"])):
        if event not in used:
            continue
        first = json.loads(initial)
        last = json.loads(late) if late else {}
        if first.get("schema") != 1 or not first.get("x"):
            raise ValueError("Falta el vector original")
        valid = last.get("schema") == 1 and bool(last.get("x"))
        rows.append((kickoff, league, verified, first, last if valid else first,
                     json.loads(original), 0 if home > away else 1 if home == away else 2))
    if (len(rows) != len(used) or len({r[0] // 86400 for r in rows}) < 10
            or len({r[1] for r in rows}) < 2):
        raise ValueError("Muestra incompleta o sin diversidad suficiente")
    return audit, json.loads(blob), rows


def develop(db):
    audit, parent, rows = closed_samples(db)
    kickoff, leagues, verified, initial, latest, original, labels = zip(*rows)
    y = np.asarray(labels)

    def replay(contexts):
        x = np.asarray([c["x"] for c in contexts], dtype=float)
        return ensemble.combine(ensemble.components(x, parent), x, leagues, parent)

    if not np.allclose(replay(initial), original, atol=1e-10, rtol=0):
        raise ValueError("No se reproduce la predicción congelada")
    # Both arms see the same snapshot. Never drop a fixture lacking late data.
    base = replay(latest)
    split = kickoff[len(rows)*2//3] // 86400 * 86400
    train = (np.asarray(kickoff) < split) & (np.asarray(verified) < split)
    test = np.asarray(kickoff) >= split
    if train.sum() < 200 or test.sum() < 100 or np.bincount(y[train], minlength=3).min() < 10:
        raise ValueError("Desarrollo cronológico insuficiente")
    def subset(mask):
        return [c for c, keep in zip(latest, mask) if keep]

    fitted = fit(base[train], subset(train), y[train])
    adjusted = predict(base[test], subset(test), fitted)
    return dict(schema=1, status="development_only", parent=audit["parent"],
                until=datetime.fromtimestamp(audit["closed"], timezone.utc).date().isoformat(),
                used=audit["used"], late=sum(a is not b for a, b in zip(initial, latest)),
                training=int(train.sum()), embargo=int((~train & ~test).sum()),
                diagnostic=dict(reference=metrics(base[test], y[test]),
                                contextual=metrics(adjusted, y[test])),
                residual=fit(base, latest, y))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        result = develop(db)
    payload = json.dumps(result, allow_nan=False, indent=2)
    with args.output.open("x", encoding="utf8") as handle:
        handle.write(payload)
