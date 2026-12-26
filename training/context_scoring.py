"""Paired predictions for the isolated third cohort only."""
import json

import numpy as np

from sofascore import ensemble
from sofascore.paired_metrics import _probabilities
from training import context_candidate


def score(payload, model, league):
    if payload.get("schema") != 1 or "error" in payload:
        raise ValueError("Contexto no verificable")
    x = np.asarray(payload.get("x"), dtype=float)
    if x.ndim != 1 or not x.size or not np.isfinite(x).all():
        raise ValueError("Vector prepartido inválido")
    x = x[None, :]
    base = ensemble.combine(ensemble.components(x, model), x, [str(league)], model)
    if base.shape != (1, 3) or not _probabilities(base[0].tolist()):
        raise ValueError("Control inválido")
    trial = model["context_trial"]
    adjusted = context_candidate.predict(base, [payload], trial["residual"])
    if adjusted.shape != (1, 3) or not _probabilities(adjusted[0].tolist()):
        raise ValueError("Candidato inválido")
    return dict(control=base[0].tolist(), candidate=adjusted[0].tolist())


def attach(payload, analysis, model, reference):
    league = str((analysis["match"].get("tournament") or {}).get("id"))
    paired = score(payload, model, league)
    paired.update(reference=json.loads(reference), league=league)
    payload["trial"] = paired
    return json.dumps(paired["candidate"])


def select(db, rows):
    """Select one common timestamp before looking at performance, never mix phases."""
    snapshots = {}
    for event, phase, payload in db.execute("""
            SELECT c.id,c.phase,c.payload FROM prematch_context c
            JOIN fixtures f USING(id) JOIN predictions p USING(id)
            WHERE f.registered<=p.created AND p.created<f.kickoff
            AND ((c.phase='initial' AND c.observed=p.created)
              OR (c.phase='late' AND c.observed>p.created AND f.kickoff-c.observed BETWEEN 300 AND 4500))
            ORDER BY c.phase"""):
        trial = json.loads(payload).get("trial")
        if trial:
            snapshots[event] = (phase, trial)
    selected, controls = [], {}
    for event, kickoff, base, candidate, h, a in rows:
        phase, trial = snapshots.get(event, (None, {}))
        if phase and all(_probabilities(trial.get(key)) for key in ("reference","control","candidate")):
            if phase == "initial" and (not candidate or json.loads(candidate) != trial["candidate"]
                                       or json.loads(base) != trial["reference"]):
                raise ValueError("Pronóstico inicial inconsistente")
            base = json.dumps(trial["reference"])
            candidate = json.dumps(trial["candidate"])
            controls[event] = (phase, trial["control"])
        else:
            candidate = None
        selected.append((event, kickoff, base, candidate, h, a))
    return selected, controls
