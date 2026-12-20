"""Generate a shadow calibrator only after the independent cohort closes."""
import argparse
import hashlib
import json
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from sofascore import ensemble, probability_calibration
from training import prospective as p


def recalibrate(parent, samples):
    """Reuse the frozen components. Split complete UTC days before examining labels."""
    days = np.array([row[0] // 86400 for row in samples])
    split = days[len(days)*2//3]
    fit = days < split
    if fit.sum() < 60 or (~fit).sum() < 30:
        return None
    x = np.asarray([row[1] for row in samples], dtype=float)
    leagues = [row[2] for row in samples]
    y = np.asarray([row[3] for row in samples])
    raw = ensemble.components(x, parent)
    original = ensemble.combine(raw, x, leagues, parent)
    if not np.allclose(original, [row[4] for row in samples], atol=1e-10, rtol=0):
        raise ValueError("Las variables guardadas no reproducen la reserva")
    if np.bincount(y[fit], minlength=3).min() < 8:
        return None
    child = dict(parent)
    child.pop("calibrator")
    mixed = ensemble.combine(raw, x, leagues, child)
    child["calibrator"] = probability_calibration.fit(mixed[fit], y[fit])
    child["calibration_weight"] = float(fit.sum() / (fit.sum() + 2000))
    adjusted = ensemble.combine(raw, x, leagues, child)
    bins = defaultdict(lambda: [0, 0])
    for probs, actual in zip(adjusted[~fit], y[~fit]):
        pair = bins[str(int(probs.max()*10))]
        pair[0] += int(probs.argmax() == actual)
        pair[1] += 1
    child["confidence"] = dict(bins)
    child["calibration_n"] = int(fit.sum())
    return child


def close(db):
    """Snapshot cohort membership, training inputs and output together, once."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM learning").fetchone():
            return
        report = p.report(db)
        if "cohort" not in report:
            return
        digest, baseline, content = db.execute("SELECT digest,baseline,model FROM protocol").fetchone()
        if (baseline != p.REF or hashlib.sha256(content).hexdigest() != digest
                or db.execute("SELECT digest FROM runtime").fetchone() != (p.inference_digest(),)):
            raise ValueError("Modelo o entorno distinto del registrado")
        parent = json.loads(content)
        closed = time.time()
        end = date.fromisoformat(report["until"])
        cutoff = (end.toordinal() - date(1970, 1, 1).toordinal() + 1) * 86400
        if closed < cutoff:
            return
        rows = [r for r in p.eligible_rows(db) if r[1] < cutoff]
        observations = {event: (league, verified, payload) for event, league, verified, payload in
                        db.execute("""SELECT f.id,f.league,v.observed,c.payload FROM fixtures f
                        JOIN predictions pr ON pr.id=f.id JOIN verified_at v ON v.id=f.id
                        LEFT JOIN prematch_context c ON c.id=f.id AND c.phase='initial'
                          AND c.observed=pr.created WHERE f.kickoff<?""", (cutoff,))}
        samples, ids = [], []
        for event, kickoff, base, candidate, h, a in rows:
            if not base or not candidate or event not in observations:
                continue
            league, verified, payload = observations[event]
            if not payload or not kickoff < verified <= closed:
                continue
            context = json.loads(payload)
            if context.get("schema") != 1 or not context.get("x"):
                continue
            samples.append((kickoff, context["x"], league, 0 if h > a else 1 if h == a else 2,
                            json.loads(candidate)))
            ids.append(event)
        manifest = dict(until=end.isoformat(), closed=closed, parent=digest,
                        cohort=[row[0] for row in rows], used=ids, training_count=len(ids),
                        excluded=[r[0] for r in db.execute("""SELECT id FROM voided JOIN fixtures
                            USING(id) WHERE kickoff<? ORDER BY id""", (cutoff,))],
                        status="insufficient_context")
        artifact = None
        # The first 20 matches predate storage of inputs. Never backfill them.
        if len(ids) >= .95 * report["experimental"]["n"]:
            child = recalibrate(parent, samples)
            if child:
                until = datetime.fromtimestamp(closed, timezone.utc).date()
                child.update(until=max(parent["until"], until.toordinal()),
                             version=f"recalibrated-{until.isoformat()}-{digest[:12]}")
                # Only calibration changes the probabilities. Keep the old parameters
                # to produce a simultaneous control on the next independent cohort.
                child["calibration_control"] = dict(parent=digest,
                    calibrator=parent["calibrator"], weight=parent["calibration_weight"])
                artifact = json.dumps(child, allow_nan=False, separators=(",", ":")).encode()
                manifest.update(status="requires_new_cohort",
                                sha256=hashlib.sha256(artifact).hexdigest())
        db.execute("INSERT INTO learning VALUES(1,?,?)", (json.dumps(manifest), artifact))


def artifact_bytes(db):
    row = db.execute("SELECT manifest,artifact FROM learning WHERE id=1").fetchone()
    if not row or not row[1]:
        raise ValueError("Aún no existe un candidato de una cohorte cerrada")
    if hashlib.sha256(row[1]).hexdigest() != json.loads(row[0])["sha256"]:
        raise ValueError("Artefacto alterado")
    return row[1]


def successor(db, next_db):
    """Keep every event previously registered, including pending fixtures, out of the next run."""
    if db.execute("SELECT digest FROM runtime").fetchone() != (p.inference_digest(),):
        raise ValueError("Cambió el código de inferencia de la reserva")
    child = p.initialize(next_db, artifact_bytes(db))
    with next_db:
        next_db.executemany("INSERT OR IGNORE INTO previous_fixtures VALUES(?)",
                            db.execute("SELECT id FROM fixtures"))
        if next_db.execute("SELECT 1 FROM previous_fixtures JOIN fixtures USING(id) LIMIT 1").fetchone():
            raise ValueError("Las reservas comparten partidos")
    return child


def export(db, destination):
    content = artifact_bytes(db)
    with destination.open("xb") as handle:
        handle.write(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=p.DATABASE)
    parser.add_argument("--export", type=Path, required=True)
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        export(db, args.export)
