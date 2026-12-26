"""Freeze the contextual challenger for a third, independent prospective cohort."""
import hashlib
import json
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from training import context_candidate, progressive, prospective


_INFERENCE_FILES = (
    "context_features", "context_candidate", "lineup_context", "schedule_context",
    "prematch_context", "context_trial", "context_scoring", "prospective",
)


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def _inference_digest():
    root = Path(__file__).parent
    try:
        files = {name: _digest((root / f"{name}.py").read_bytes().replace(b"\r\n", b"\n"))
                 for name in _INFERENCE_FILES}
    except OSError as exc:
        raise ValueError("Falta código de inferencia contextual") from exc
    return _digest(_encode(files))


def validate(model):
    """Verify the frozen contextual inference without reopening either learning database."""
    if "context_trial" in model:
        origin = model.get("context_trial_origin")
        if not isinstance(origin, dict) or origin.get("inference") != _inference_digest():
            raise ValueError("Cambió el código de inferencia contextual")


def _protocol(db):
    row = db.execute("SELECT digest,baseline,model FROM protocol WHERE id=1").fetchone()
    if (row is None or row[1] != prospective.REF or row[0] != _digest(row[2])
            or tuple(db.execute("SELECT digest FROM runtime WHERE id=1").fetchone() or ())
            != (prospective.inference_digest(),)):
        raise ValueError("Modelo o inferencia distintos de la reserva")
    return row[0], row[2]


def _source(db):
    digest, content = _protocol(db)
    artifact = progressive.artifact_bytes(db)
    audit, model, _ = context_candidate.closed_samples(db)
    if audit["status"] != "requires_new_cohort" or "context_trial" in model:
        raise ValueError("Se requiere un aprendizaje cerrado y completo")
    return digest, content, artifact, audit, model


def _ids(db, table):
    return {row[0] for row in db.execute(f"SELECT id FROM {table}")}


def _utc_day(timestamp=None):
    instant = (datetime.now(timezone.utc) if timestamp is None
               else datetime.fromtimestamp(timestamp, timezone.utc))
    return instant.date().toordinal()


@contextmanager
def _read_snapshot(db):
    db.execute("SAVEPOINT context_trial_source")
    try:
        yield
    finally:
        db.execute("RELEASE context_trial_source")


class _AtomicInitializer:
    """Run the shared initializer without its implicit SQLite commits."""

    def __init__(self, db):
        self.execute = db.execute

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def freeze(first, second, trial):
    """Create or verify a third protocol from two completed, related learning cohorts."""
    if first is second or first is trial or second is trial or trial.in_transaction:
        raise ValueError("Se requieren tres reservas independientes")
    with ExitStack() as stack:
        for source in (first, second):
            stack.enter_context(_read_snapshot(source))
        first_digest, _, first_artifact, first_audit, parent = _source(first)
        second_digest, second_content = _protocol(second)
        if second_content != first_artifact:
            raise ValueError("La segunda reserva no corresponde al artefacto de la primera")
        # Only the first snapshot contributes to fitting. A second recalibration
        # need not have succeeded, but the second evaluation must be over.
        closed = second.execute("SELECT manifest FROM learning WHERE id=1").fetchone()
        if not closed:
            raise ValueError("Segunda reserva abierta")
        second_audit = json.loads(closed[0])
        if (second_audit["parent"] != second_digest
                or second_audit["closed"] <= first_audit["closed"]
                or _utc_day(second_audit["closed"]) > _utc_day()
                or len(second_audit["cohort"]) < 500
                or _utc_day(second_audit["closed"]) <= datetime.fromisoformat(second_audit["until"]).toordinal()):
            raise ValueError("Cierre de la segunda reserva inválido")
        first_fixtures = _ids(first, "fixtures")
        first_previous = _ids(first, "previous_fixtures")
        second_fixtures = _ids(second, "fixtures")
        second_previous = _ids(second, "previous_fixtures")
        if (first_fixtures & first_previous
                or second_fixtures & (first_fixtures | first_previous | second_previous)):
            raise ValueError("Las reservas de aprendizaje comparten partidos")
        excluded = first_fixtures | first_previous | second_fixtures | second_previous
        origin = dict(inference=_inference_digest(), first=first_digest, second=second_digest,
                      first_learning=_digest(_encode(first_audit)),
                      second_learning=_digest(_encode(second_audit)),
                      excluded=_digest(_encode(sorted(excluded))))
        earliest = max(parent["until"], _utc_day(first_audit["closed"]),
                       _utc_day(second_audit["closed"]))
        return _freeze_trial(first, trial, parent, excluded, origin, earliest)


def _freeze_trial(first, trial, parent, excluded, origin, earliest):
    with trial:
        trial.execute("BEGIN IMMEDIATE")
        has_schema = trial.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='protocol'").fetchone()
        if has_schema and trial.execute("SELECT 1 FROM protocol").fetchone():
            _, content = _protocol(trial)
            model = json.loads(content)
            validate(model)
            created = trial.execute("SELECT created FROM protocol WHERE id=1").fetchone()[0]
            if (model.get("context_trial_origin") != origin or "context_trial" not in model
                    or model.get("until") != max(earliest, _utc_day(created))
                    or _ids(trial, "previous_fixtures") != excluded
                    or _ids(trial, "fixtures") & excluded):
                raise ValueError("La reserva contextual pertenece a otro ensayo")
            return model
        if trial.execute("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").fetchone():
            raise ValueError("Se requiere una base vacía para el ensayo contextual")
        model = dict(parent, context_trial=context_candidate.develop(first),
                     context_trial_origin=origin, until=max(earliest, _utc_day()))
        model = prospective.initialize(_AtomicInitializer(trial), _encode(model))
        created = trial.execute("SELECT created FROM protocol WHERE id=1").fetchone()[0]
        if model["until"] != max(earliest, _utc_day(created)):
            raise ValueError("Cambió el día UTC durante la congelación del ensayo")
        trial.executemany("INSERT INTO previous_fixtures VALUES(?)",
                          ((event,) for event in sorted(excluded)))
        return model
