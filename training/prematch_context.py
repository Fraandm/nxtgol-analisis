"""Numeric features known at prediction time, isolated from evaluation labels."""
import json
import time

import numpy as np

from sofascore import ensemble as e
from sofascore.exceptions import NetworkError, NotFoundError


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS prematch_context (
        id INTEGER NOT NULL, phase TEXT NOT NULL CHECK(phase IN ('initial','late')),
        observed REAL NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(id,phase))""")


def inputs(analysis, model):
    match = analysis["match"]
    today = e.day(match["start_timestamp"])
    names = [(match.get(s+"_team") or {}).get("name") for s in e.SIDES]
    histories = [((analysis.get("teams") or {}).get(s) or {}).get("matches") or []
                 for s in e.SIDES]
    ratings = model["ratings"]
    forms = [e.form(rows, today, ratings) for rows in histories]
    gap = ratings.get(names[0], 0) - ratings.get(names[1], 0)
    lineup = e.lineup_features(*(e.players(analysis.get("lineups"), s) for s in e.SIDES))
    stage = e.importance(match, analysis.get("standings") or {})
    x = e.features(*forms, gap, lineup, stage)
    if model.get("strength_v2"):
        x += e.strength_features(histories, today, ratings, names)
    return x


def describe(analysis, model, candidate=None):
    from training import lineup_context, schedule_context
    x = inputs(analysis, model)
    league = str((analysis["match"].get("tournament") or {}).get("id"))
    if candidate is not None:
        matrix = np.asarray([x])
        replay = e.combine(e.components(matrix, model), matrix, [league], model)[0]
        if not np.allclose(replay, json.loads(candidate), rtol=0, atol=1e-10):
            raise ValueError("Las variables no reproducen la predicción original")
    return dict(schema=1, x=x, lineup=lineup_context.describe(analysis),
                schedule=schedule_context.describe(analysis))


def save(db, event, phase, observed, payload):
    encoded = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    return db.execute("""
        INSERT OR IGNORE INTO prematch_context
        SELECT f.id, ?, ?, ? FROM fixtures f JOIN predictions p USING(id)
        WHERE f.id=? AND p.created<=? AND ?<f.kickoff
        AND ((?='initial' AND ?=p.created) OR
             (?='late' AND ?>p.created AND f.kickoff-? BETWEEN 300 AND 4500))
        AND NOT EXISTS (SELECT 1 FROM voided v WHERE v.id=f.id)
        """, (phase, observed, encoded, event, observed, observed, phase, observed,
              phase, observed, observed)).rowcount == 1


def late_cycle(db, source, model, limit, *, baseline=None):
    """One independent snapshot 5–75 minutes before kickoff. Never revise a pick."""
    now = time.time()
    pending = db.execute("""
        SELECT f.id, f.kickoff FROM fixtures f JOIN predictions p USING(id)
        WHERE f.kickoff-? BETWEEN 300 AND 4500
        AND NOT EXISTS (SELECT 1 FROM prematch_context c WHERE c.id=f.id AND phase='late')
        AND NOT EXISTS (SELECT 1 FROM voided v WHERE v.id=f.id)
        ORDER BY f.kickoff,f.id LIMIT ?""", (now, limit)).fetchall()
    for event, kickoff in pending:
        if kickoff-time.time() < 300:
            continue
        try:
            if kickoff-time.time() > 1800 and not source.confirmed(event):
                continue
            analysis = source.analysis(event)
            match = analysis["match"]
            if (match.get("id") != event or match.get("start_timestamp") != kickoff
                    or match.get("status_type") != "notstarted" or analysis.get("actual")):
                continue
            # Allow another attempt for unconfirmed lineups until the last half hour.
            if not (analysis.get("lineups") or {}).get("confirmed") and kickoff-time.time() > 1800:
                continue
            payload = describe(analysis, model)
            if "context_trial" in model:
                from training.context_scoring import attach
                from training.prospective import vector
                summary = baseline.simulate_match(analysis, iterations=50000, seed=42)
                if not e.forecast(analysis, summary, model=model)["models"]:
                    continue
                attach(payload, analysis, model, vector(summary["probabilities"]["winner"]))
            with db:
                save(db, event, "late", time.time(), payload)
        except (NetworkError, NotFoundError, ValueError, TypeError, KeyError) as exc:
            print(event, type(exc).__name__, flush=True)
