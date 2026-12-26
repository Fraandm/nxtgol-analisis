"""Append-only prospective comparison against the published NxtGol baseline."""
import argparse
import hashlib
import json
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sofascore import ensemble
from sofascore.exceptions import NetworkError, NotFoundError
from sofascore.paired_metrics import _accuracy_interval, _probabilities
from training import prematch_context
from training.prospective_source import FixtureVoided, Source
from training.reference_212 import REF, reference
from training.train_ensemble import metrics, beats


START = "2026-12-22"
DATABASE = Path(__file__).with_name("data") / "prospective_adaptive.db"


def inference_digest():
    root = Path(ensemble.__file__).parent
    names = ("ensemble", "relative_strength", "adaptive", "probability_calibration",
             "form", "normalize")
    return hashlib.sha256(b"".join((root / (name+".py")).read_bytes().replace(b"\r\n", b"\n")
                                   for name in names)).hexdigest()


def initialize(db, artifact=None):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS protocol (id INTEGER PRIMARY KEY CHECK(id=1),
            digest TEXT, baseline TEXT, model BLOB, created REAL);
        CREATE TABLE IF NOT EXISTS fixtures (id INTEGER PRIMARY KEY, kickoff INTEGER,
            league TEXT, registered REAL, CHECK(registered < kickoff));
        CREATE TABLE IF NOT EXISTS predictions (id INTEGER PRIMARY KEY, created REAL,
            base TEXT, candidate TEXT, snapshot TEXT);
        CREATE TABLE IF NOT EXISTS results (id INTEGER PRIMARY KEY, home INTEGER, away INTEGER);
        CREATE TABLE IF NOT EXISTS verified_at (id INTEGER PRIMARY KEY, observed REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS learning (
            id INTEGER PRIMARY KEY CHECK(id=1), manifest TEXT NOT NULL, artifact BLOB);
        CREATE TABLE IF NOT EXISTS previous_fixtures (id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS voided (
            id INTEGER PRIMARY KEY, checked REAL NOT NULL,
            reason TEXT NOT NULL CHECK(reason IN ('cancelled','postponed','rescheduled')),
            revised_kickoff INTEGER);
        CREATE TABLE IF NOT EXISTS runtime (id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT);
        CREATE TABLE IF NOT EXISTS schedules (
            day TEXT NOT NULL, checked REAL NOT NULL, fixtures INTEGER NOT NULL,
            failures TEXT NOT NULL);
    """)
    prematch_context.initialize(db)
    if artifact is not None:
        content = artifact if isinstance(artifact, bytes) else artifact.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        model = json.loads(content)
        if not model.get("adaptive") or not model.get("calibrator"):
            raise ValueError("Se requiere el modelo adaptativo completo")
        with db:
            db.execute("INSERT OR IGNORE INTO protocol VALUES(1,?,?,?,?)",
                       (digest, REF, content, time.time()))
    row = db.execute("SELECT digest,baseline,model FROM protocol").fetchone()
    if row is None:
        raise ValueError("Inicializa la reserva con --model")
    if (row[1] != REF or row[0] != hashlib.sha256(row[2]).hexdigest()
            or (artifact is not None and digest != row[0])):
        raise ValueError("La reserva pertenece a otro modelo")
    with db:
        db.execute("INSERT OR IGNORE INTO runtime VALUES(1,?)", (inference_digest(),))
    return json.loads(row[2])


def approved(candidate, database=DATABASE):
    """Only the exact evaluated artifact can use this prospective result."""
    if not database.is_file() or not candidate.is_file():
        return False
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    with closing(sqlite3.connect(database.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        protocol = db.execute("SELECT digest,baseline,model FROM protocol").fetchone()
        if (not protocol or protocol[0] != digest or protocol[1] != REF
                or hashlib.sha256(protocol[2]).hexdigest() != digest):
            return False
        if db.execute("SELECT digest FROM runtime").fetchone() != (inference_digest(),):
            return False
        if "context_trial" in json.loads(protocol[2]):
            return False  # Shadow evidence is never an installable ensemble.
        return report(db)["passed"]


def register(db, fixtures, now, *, day=None, failures=()):
    with db:
        if day:
            db.execute("INSERT INTO schedules VALUES(?,?,?,?)",
                       (day, now, len(fixtures), json.dumps(sorted(set(failures)))))
        for match in fixtures:
            kickoff = match["kickoff"]
            if match["status"] != "notstarted" or kickoff <= now:
                continue
            if datetime.fromtimestamp(kickoff, timezone.utc).date().isoformat() < START:
                continue
            db.execute("""INSERT OR IGNORE INTO fixtures
                SELECT ?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM previous_fixtures WHERE id=?)""",
                       (match["id"], kickoff, match["league"], now, match["id"]))


def vector(winner):
    p = _probabilities([winner.get(label) for label in ensemble.LABELS])
    if p is None:
        raise ValueError("Probabilidades inválidas")
    return json.dumps(p)


def calibration_control(model, payload, league):
    prior = model["calibration_control"]
    original = dict(model, calibrator=prior["calibrator"], calibration_weight=prior["weight"])
    x = np.asarray([payload["x"]], dtype=float)
    probs = ensemble.combine(ensemble.components(x, original), x, [league], original)[0]
    return dict(parent=prior["parent"], probabilities=probs.tolist())


def record(db, source, baseline, model, event, kickoff):
    analysis = source.analysis(event)
    match = analysis["match"]
    if (match.get("id") != event or match.get("status_type") != "notstarted"
            or match.get("start_timestamp") != kickoff or analysis.get("actual")):
        return False
    snapshot = hashlib.sha256(json.dumps(analysis, sort_keys=True).encode()).hexdigest()
    summary = baseline.simulate_match(analysis, iterations=50000, seed=42)
    base = vector(summary["probabilities"]["winner"])
    prediction = ensemble.forecast(analysis, summary, model=model)
    candidate = vector(prediction["winner"]) if prediction["models"] else None
    try:
        payload = prematch_context.describe(analysis, model, candidate)
        if "context_trial" in model and candidate:
            from training.context_scoring import attach
            candidate = attach(payload, analysis, model, base)
        if candidate and model.get("calibration_control"):
            league = str((match.get("tournament") or {}).get("id"))
            payload["control"] = calibration_control(model, payload, league)
        json.dumps(payload, allow_nan=False)
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        # A diagnostic failure must never remove a valid prediction from the cohort.
        payload = {"schema": 1, "error": type(exc).__name__}
        if "context_trial" in model:
            candidate = None
    created = time.time()
    if created >= kickoff:
        return False
    with db:
        changed = db.execute("""
            INSERT OR IGNORE INTO predictions SELECT id,?,?,?,? FROM fixtures
            WHERE id=? AND kickoff=? AND registered<=? AND kickoff>?
        """, (created, base, candidate, snapshot, event, kickoff, created, created))
        if changed.rowcount:
            prematch_context.save(db, event, "initial", created, payload)
    return changed.rowcount == 1


def verify(db, source, now):
    for event, kickoff in db.execute("""
        SELECT f.id,f.kickoff FROM fixtures f LEFT JOIN results r ON r.id=f.id
        LEFT JOIN voided v ON v.id=f.id
        WHERE r.id IS NULL AND v.id IS NULL AND f.kickoff < ? ORDER BY f.kickoff,f.id
    """, (now-5400,)).fetchall():
        try:
            result = source.result(event)
        except FixtureVoided as exc:
            with db:
                db.execute("INSERT OR IGNORE INTO voided VALUES(?,?,?,NULL)",
                           (event, now, exc.reason))
            continue
        except (NetworkError, NotFoundError):
            continue
        if result:
            with db:
                if result[0] == kickoff:
                    inserted = db.execute("INSERT OR IGNORE INTO results VALUES(?,?,?)", (event, *result[1]))
                    if inserted.rowcount:
                        db.execute("INSERT INTO verified_at VALUES(?,?)", (event, time.time()))
                elif type(result[0]) is int and result[0] > 0:
                    db.execute("INSERT OR IGNORE INTO voided VALUES(?,?,?,?)",
                               (event, now, "rescheduled", result[0]))


def eligible_rows(db):
    return db.execute("""
        SELECT f.id,f.kickoff,p.base,p.candidate,r.home,r.away
        FROM fixtures f LEFT JOIN predictions p ON p.id=f.id
        AND p.created>=f.registered AND p.created<f.kickoff
        LEFT JOIN results r ON r.id=f.id
        WHERE NOT EXISTS (SELECT 1 FROM voided WHERE id=f.id)
        ORDER BY f.kickoff,f.id
    """).fetchall()


def compare_calibration(db, common, y, candidate, digest):
    controls = {}
    for event, payload in db.execute("""SELECT c.id,c.payload FROM prematch_context c
            JOIN predictions p ON p.id=c.id AND c.observed=p.created WHERE c.phase='initial'"""):
        control = json.loads(payload).get("control") or {}
        if control.get("parent") == digest:
            controls[event] = _probabilities(control.get("probabilities"))
    vectors = [controls.get(row[0]) for row in common]
    n = sum(v is not None for v in vectors)
    if n != len(common) or n < 500:
        return dict(n=n, complete=False, passed=False)
    previous = metrics(np.asarray(vectors), y)
    by_day = defaultdict(list)
    for row, actual, old in zip(common, y, vectors):
        delta = int(np.argmax(json.loads(row[3])) == actual) - int(np.argmax(old) == actual)
        by_day[row[1] // 86400].append(delta)
    return dict(n=n, complete=True, previous=previous,
                accuracy_delta_ci95=_accuracy_interval(by_day, n),
                passed=beats(candidate, previous)
                and candidate["away"]["precision"] >= previous["away"]["precision"]
                and candidate["away"]["f1"] >= previous["away"]["f1"]
                and candidate["away"]["brier"] <= previous["away"]["brier"]
                and candidate["draw_brier"] <= previous["draw_brier"])


def cohort_diagnostics(cohort, leagues):
    """Describe every eligible fixture, including leagues without a single pair."""
    groups = defaultdict(list)
    for row in cohort:
        groups[leagues[row[0]]].append(row)
    breakdown = {}
    for league, rows in groups.items():
        pairs = [row for row in rows if row[2] and row[3]]
        entry = dict(eligible=len(rows), paired=len(pairs), coverage=len(pairs)/len(rows),
                     missing_base=sum(not row[2] for row in rows))
        if pairs:
            y = np.array([0 if h > a else 1 if h == a else 2 for *_, h, a in pairs])
            entry["actual"] = np.bincount(y, minlength=3).tolist()
            for label, column in (("reference", 2), ("experimental", 3)):
                probs = np.array([json.loads(row[column]) for row in pairs])
                picks = probs.argmax(axis=1)
                entry[label] = dict(
                    predictions=np.bincount(picks, minlength=3).tolist(),
                    correct=np.bincount(y[picks == y], minlength=3).tolist(),
                    expected=probs.sum(axis=0).tolist(),
                    **metrics(probs, y),
                )
        breakdown[league] = entry
    return breakdown


def report(db):
    rows = eligible_rows(db)
    model = json.loads(db.execute("SELECT model FROM protocol").fetchone()[0])
    controls = None
    if "context_trial" in model:
        from training.context_trial import validate
        from training.context_scoring import select
        validate(model)
        if db.execute("SELECT digest FROM runtime").fetchone() != (inference_digest(),):
            raise ValueError("Cambió el código de inferencia de la reserva")
        rows, controls = select(db, rows)
    exclusions = dict(db.execute("SELECT reason,count(*) FROM voided GROUP BY reason"))
    leagues_by_id = dict(db.execute("SELECT id,league FROM fixtures"))
    scored = [r for r in rows if r[2] and r[4] is not None]
    pairs = [r for r in scored if r[3]]
    incomplete = [day for day, in db.execute("""SELECT day FROM schedules
        GROUP BY day HAVING MAX(failures='[]')=0 ORDER BY day""")]
    result = dict(registered=len(leagues_by_id), eligible=len(rows), exclusions=exclusions,
                  incomplete_schedule_days=incomplete,
                  baseline=sum(bool(r[2]) for r in rows),
                  candidate=sum(bool(r[3]) for r in rows), verified=len(scored),
                  paired=len(pairs), minimum=500, passed=False)
    result["context"] = {phase: {"saved": count, "errors": errors, "confirmed": confirmed}
                         for phase, count, errors, confirmed in db.execute("""
        SELECT phase,count(*),count(json_extract(payload,'$.error')),
               sum(coalesce(json_extract(payload,'$.lineup.confirmed'),0))
        FROM prematch_context GROUP BY phase""")}
    learned = db.execute("SELECT manifest FROM learning WHERE id=1").fetchone()
    if learned:
        manifest = json.loads(learned[0])
        result["learning"] = {k: manifest[k] for k in ("status", "until", "training_count")}
    # Select a cutoff by sample size and diversity only, never by performance.
    days_seen, leagues_seen = set(), set()
    for n, row in enumerate(pairs, 1):
        end = row[1] // 86400
        days_seen.add(end)
        leagues_seen.add(leagues_by_id[row[0]])
        if n >= 500 and len(days_seen) >= 10 and len(leagues_seen) >= 2:
            break
    else:
        result.update(days=len(days_seen), leagues=len(leagues_seen))
        return result
    # Close at the first qualifying UTC day, including every fixture on that day.
    cohort = [r for r in rows if r[1] // 86400 <= end]
    cutoff = (end + 1) * 86400
    if time.time() < cutoff:
        result.update(waiting_day_end=True, cutoff_utc=cutoff,
                      waiting_results=any(r[4] is None for r in cohort))
        return result
    if any(r[4] is None for r in cohort):
        result["waiting_results"] = True
        return result
    common = [r for r in cohort if r[2] and r[3]]
    y = np.array([0 if h > a else 1 if h == a else 2 for *_, h, a in common])
    base, candidate = [metrics(np.array([json.loads(r[i]) for r in common]), y) for i in (2, 3)]
    # With no experimental coverage the application retains the base prediction.
    # Report that operational comparison separately, never as additional pairs.
    covered = [r for r in cohort if r[2]]
    all_y = np.array([0 if h > a else 1 if h == a else 2 for *_, h, a in covered])
    full_base = metrics(np.array([json.loads(r[2]) for r in covered]), all_y)
    deployed = metrics(np.array([json.loads(r[3] or r[2]) for r in covered]), all_y)
    days = len({r[1] // 86400 for r in common})
    leagues = len({leagues_by_id[r[0]] for r in common})
    complete = len(covered) == len(cohort)
    deltas = defaultdict(list)
    for r, actual in zip(common, y):
        diff = int(np.argmax(json.loads(r[3])) == actual) - int(np.argmax(json.loads(r[2])) == actual)
        deltas[r[1] // 86400].append(diff)
    final_day = datetime.fromtimestamp(end * 86400, timezone.utc).date().isoformat()
    result.update(cohort=len(cohort), coverage=len(common)/len(cohort),
                  by_league=cohort_diagnostics(cohort, leagues_by_id),
                  until=final_day, accuracy_delta_ci95=_accuracy_interval(deltas, len(common)),
                  days=days, leagues=leagues,
                  operational=dict(reference=full_base, with_fallback=deployed,
                                   fallback=len(covered)-len(common)),
                  reference=base, experimental=candidate,
                  passed=complete and not any(d <= final_day for d in incomplete)
                  and days >= 10 and leagues >= 2
                  and beats(candidate, base) and beats(deployed, full_base)
                  and candidate["away"]["precision"] >= base["away"]["precision"]
                  and candidate["away"]["f1"] >= base["away"]["f1"]
                  and candidate["away"]["brier"] <= base["away"]["brier"]
                  and candidate["draw_brier"] <= base["draw_brier"])
    if controls is not None:
        previous = metrics(np.asarray([controls[r[0]][1] for r in common]), y)
        result["contextual"] = dict(control=previous,
            late=sum(controls[r[0]][0] == "late" for r in common),
            passed=beats(candidate, previous)
            and candidate["away"]["precision"] >= previous["away"]["precision"]
            and candidate["away"]["f1"] >= previous["away"]["f1"]
            and candidate["away"]["brier"] <= previous["away"]["brier"]
            and candidate["draw_brier"] <= previous["draw_brier"])
        result["passed"] = (result["passed"] and result["contextual"]["passed"]
                            and len(common) == len(cohort))
    control = model.get("calibration_control")
    if control:
        comparison = compare_calibration(db, common, y, candidate, control["parent"])
        result["recalibration"] = comparison
        result["passed"] = result["passed"] and comparison["passed"]
    return result


def cycle(db, source, model, limit):
    if db.execute("SELECT digest FROM runtime").fetchone()[0] != inference_digest():
        raise ValueError("Cambió el código de inferencia de la reserva")
    if "cohort" in report(db):
        if "context_trial" in model:
            return
        from training.progressive import close
        close(db)
        return
    now = datetime.fromtimestamp(time.time(), timezone.utc)
    verify(db, source, time.time())
    progress = report(db)
    if "cohort" in progress:
        if "context_trial" in model:
            return
        from training.progressive import close
        close(db)
        return
    # Before midnight a later fixture on the same day still needs its preview.
    cutoff = progress.get("cutoff_utc")
    if progress.get("waiting_results") and cutoff is None:
        return
    for offset in range(4):
        if cutoff is not None and (now + timedelta(days=offset)).timestamp() >= cutoff:
            break
        day = (now + timedelta(days=offset)).date().isoformat()
        if day >= START and ensemble.day(day) > model["until"]:
            try:
                fixtures = source.schedule(day)
            except (NetworkError, NotFoundError):
                register(db, [], time.time(), day=day, failures=["schedule"])
                continue
            if "context_trial" in model:
                fixtures = [f for f in fixtures if ensemble.day(f["kickoff"]) > model["until"]]
            register(db, fixtures, time.time(), day=day, failures=source.failed_tournaments)
    pending = db.execute("""
        SELECT f.id,f.kickoff FROM fixtures f LEFT JOIN predictions p ON p.id=f.id
        WHERE p.id IS NULL AND f.kickoff > ? AND (? IS NULL OR f.kickoff < ?)
        ORDER BY f.kickoff,f.id LIMIT ?
    """, (time.time(), cutoff, cutoff, limit)).fetchall()
    if pending:
        with reference() as baseline:
            for event, kickoff in pending:
                if kickoff > time.time():
                    try:
                        saved = record(db, source, baseline, model, event, kickoff)
                    except (NetworkError, NotFoundError, ValueError) as exc:
                        print(event, type(exc).__name__, flush=True)
                        continue
                    print(event, "registrado" if saved else "excluido", flush=True)


def operate(db, model, args):
    if args.capture:
        cycle(db, Source(), model, args.limit)
    elif args.late_context and "cohort" not in report(db):
        if db.execute("SELECT digest FROM runtime").fetchone()[0] != inference_digest():
            raise ValueError("Cambió el código de inferencia de la reserva")
        if "context_trial" in model:
            with reference() as baseline:
                prematch_context.late_cycle(db, Source(), model, args.limit, baseline=baseline)
        else:
            prematch_context.late_cycle(db, Source(), model, args.limit)
    return report(db)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path)
    parser.add_argument("--database", type=Path, default=DATABASE)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--capture", action="store_true")
    operation.add_argument("--late-context", action="store_true")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.limit <= 0:
        parser.error("--limit debe ser positivo")
    with closing(sqlite3.connect(args.database)) as db:
        model = initialize(db, args.model)
        status = operate(db, model, args)
        if (args.database.resolve() == DATABASE.resolve()
                and status.get("learning", {}).get("status") == "requires_new_cohort"):
            from training.progressive import successor
            path = DATABASE.with_suffix(".next.db")
            if path.exists() or args.capture:
                with closing(sqlite3.connect(path)) as next_db:
                    child = successor(db, next_db)
                    status["next"] = operate(next_db, child, args)
                    if status["next"].get("learning") and "cohort" in status["next"]:
                        from training.context_trial import freeze
                        trial_path = DATABASE.with_suffix(".context.db")
                        if trial_path.exists() or args.capture:
                            with closing(sqlite3.connect(trial_path)) as trial:
                                contextual = freeze(db, next_db, trial)
                                status["context_trial"] = operate(trial, contextual, args)
        print(json.dumps(status, indent=2))
