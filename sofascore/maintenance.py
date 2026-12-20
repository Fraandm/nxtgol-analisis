"""Local profile maintenance, deliberately separate from training databases."""
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time


HISTORY = ("matches", "predictions", "analyses", "prematch_predictions",
           "prematch_alternatives", "performance_versions", "performance_samples", "scouting")
BACKUP = re.compile(r"(?:history-\d{4}-\d\d-\d\d|before-restore-\d+)\.db")


def session(store, payload=None):
    if not store:
        return {}
    target = store.path.parent / "last-session.json"
    if payload is None:
        try:
            return json.loads(target.read_bytes())
        except (OSError, ValueError):
            return {}
    view, day, match = (payload.get(k) for k in ("view", "day", "match"))
    if (view not in ("desk","radar","matches","live","journal","performance","validation",
                     "previews","explorer","model","diagnostics")
            or not isinstance(day, str) or date.fromisoformat(day).isoformat() != day
            or (match is not None and (type(match) is not int or match <= 0))):
        raise ValueError("Sesión no válida")
    with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as f:
        json.dump(dict(view=view, day=day, match=match), f)
    try:
        os.replace(f.name, target)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return {"ok": True}


def backups(store):
    folder = store.path.parent / "backups"
    if not folder.is_dir() or folder.resolve().parent != store.path.parent.resolve():
        return {}
    return {f.name:f for f in folder.iterdir() if BACKUP.fullmatch(f.name)
            and not f.is_symlink() and f.is_file() and f.resolve().parent == folder.resolve()}


def inspect_store(store):
    if not store:
        return {"available": False}
    from .native_histogram import load_counter
    items = [dict(name=name, bytes=f.stat().st_size, stamp=f.stat().st_mtime)
             for name,f in backups(store).items()]
    result = dict(available=True, native=load_counter() is not None, ok=False,
                  bytes=store.path.stat().st_size, backups=sorted(items, key=lambda x:-x["stamp"]))
    try:
        with store._connection() as db:
            result.update(ok=db.execute("PRAGMA quick_check").fetchone()[0] == "ok",
                          analyses=db.execute("SELECT count(*) FROM analyses").fetchone()[0],
                          predictions=db.execute("SELECT count(*) FROM predictions").fetchone()[0])
    except sqlite3.DatabaseError:
        pass
    return result


def restore(store, payload):
    if not store or payload.get("confirmation") != "RESTAURAR":
        raise ValueError("Confirma la restauración.")
    source = backups(store).get(str(payload.get("name")))
    if not source:
        raise ValueError("Copia no disponible.")
    before = source.parent / f"before-restore-{time.time_ns()}.db"
    with store._write_lock, closing(sqlite3.connect(
            store.path.resolve().as_uri()+"?mode=rw", uri=True, timeout=10)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("ATTACH DATABASE ? AS saved", (source.resolve().as_uri()+"?mode=ro",))
        if db.execute("PRAGMA saved.integrity_check").fetchone()[0] != "ok":
            raise ValueError("Copia dañada.")
        for table in HISTORY:
            cols = lambda schema: [r[1:4] for r in db.execute(f"PRAGMA {schema}.table_info({table})")]
            if (not db.execute("SELECT 1 FROM saved.sqlite_master WHERE type='table' AND name=?",
                               (table,)).fetchone() or cols("saved") != cols("main")):
                raise ValueError("La copia no corresponde a esta versión del historial.")
        # Lock out competing writers. A separate WAL reader can back up the committed state.
        db.execute("BEGIN IMMEDIATE")
        with tempfile.NamedTemporaryFile(dir=source.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            with closing(sqlite3.connect(store.path)) as reader, closing(sqlite3.connect(tmp)) as dst:
                reader.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("No se pudo verificar el respaldo previo.")
            os.replace(tmp, before)
        finally:
            tmp.unlink(missing_ok=True)
        for table in reversed(HISTORY):
            db.execute(f"DELETE FROM main.{table}")
        for table in HISTORY:
            db.execute(f"INSERT INTO main.{table} SELECT * FROM saved.{table}")
        if db.execute("PRAGMA main.integrity_check").fetchone()[0] != "ok":
            raise ValueError("Restauración cancelada por un fallo de integridad.")
    return {"ok": True, "backup":before.name}
