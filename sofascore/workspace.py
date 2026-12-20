"""Operaciones de jornada, almacenamiento local y análisis paralelo acotado."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import os
import sqlite3
import tempfile
import threading
import time
from pathlib import Path


def backup(store, today=None):
    """Instantánea consistente incluso en modo WAL. Conservar siete días de uso."""
    stamp = (today or date.today()).isoformat()
    folder = store.path.parent / "backups"
    target = folder / f"history-{stamp}.db"
    if target.exists():
        return target
    with store._connection() as source:
        if not source.execute("SELECT 1 FROM predictions UNION ALL SELECT 1 FROM analyses LIMIT 1").fetchone():
            return None
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            dest = sqlite3.connect(tmp)
            try:
                source.backup(dest, pages=256)
                if dest.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("La copia del historial no superó la comprobación.")
            finally:
                dest.close()
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
    for old in sorted(folder.glob("history-????-??-??.db"))[:-7]:
        old.unlink(missing_ok=True)
    return target


def saved_analysis(store, match_id, window):
    if store is None:
        return None
    with store._connection() as db:
        row = db.execute("SELECT payload FROM analyses WHERE match_id=? AND window=? ORDER BY id DESC LIMIT 1",
                         (match_id, str(window))).fetchone()
    if row:
        result = json.loads(row[0])
        result.setdefault("warnings", []).append("Sin conexión. Análisis local del " + str(result.get("generated_at", "archivo")))
        result["offline"] = True
        return result


def layout(store, settings=None):
    """Combina solo los ajustes modificados, incluso entre ventanas de distintos procesos."""
    if store is None:
        raise ValueError("Almacenamiento no disponible")
    with store._write_lock, store._connection() as db:
        if settings is not None:
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM workspace_layout WHERE id=1").fetchone()
        current = json.loads(row[0]) if row else {}
        if settings is None:
            return current
        changes = dict(settings)
        if "alerts" in changes:
            if not isinstance(changes["alerts"], dict):
                raise ValueError("Alertas no válidas")
            changes["alerts"] = {**current.get("alerts", {}), **changes["alerts"]}
        current.update(changes)
        value = json.dumps(current)
        if len(value) > 65536:
            raise ValueError("Demasiados filtros guardados")
        db.execute("INSERT OR REPLACE INTO workspace_layout(id,payload) VALUES (1,?)", (value,))
        return current


def remember(store, key, matches=None):
    if not store:
        return None
    name = json.dumps(key)
    with store._write_lock, store._connection() as db:
        if matches is not None:
            db.execute("INSERT OR REPLACE INTO offline_days VALUES(?,?,?)", (name,time.time(),json.dumps(matches)))
            db.execute("DELETE FROM offline_days WHERE key NOT IN (SELECT key FROM offline_days ORDER BY stamp DESC LIMIT 60)")
            return
        row = db.execute("SELECT stamp,payload FROM offline_days WHERE key=?", (name,)).fetchone()
    return {"stamp": row[0], "matches": json.loads(row[1])} if row else None


def details(analysis, summary=None):
    teams = analysis.get("teams") or {}
    ref = analysis.get("referee") or {}
    info = {"form": [(teams.get(side) or {}).get("form") for side in ("home","away")],
            "referee": ref.get("name"), "cards": ref.get("cards_per_match"),
            "offline": bool(analysis.get("offline"))}
    if summary:
        alt = summary.get("ensemble") or {}
        info.update(winner=summary.get("probabilities",{}).get("winner"),
                    confidence=alt.get("confidence"), quality=alt.get("quality") if alt.get("models") else None,
                    candidate=alt.get("winner") if alt.get("models") else None,
                    agreement=alt.get("agreement"), models=alt.get("models"),
                    timestamp=(summary.get("meta") or {}).get("generated_at"),
                    over25=summary.get("probabilities",{}).get("over_under",{}).get("goals",{}).get("2.5",{}).get("over"),
                    totals=summary.get("totals",{}).get("mean",{}))
    return info


def cards(store, ids):
    if not store or not ids:
        return {}
    result = {}
    with store._connection() as db:
        for start in range(0, len(ids), 400):
            chunk = ids[start:start+400]
            marks = ",".join("?" for _ in chunk)
            for mid, payload in db.execute(f"SELECT match_id,payload FROM scouting WHERE match_id IN ({marks})", chunk):
                result[mid] = json.loads(payload)
            for mid, payload in db.execute(f"""SELECT match_id,payload FROM analyses WHERE id IN
                    (SELECT MAX(id) FROM analyses WHERE match_id IN ({marks}) GROUP BY match_id)""", chunk):
                result[mid] = {**result.get(mid,{}), **details(json.loads(payload))}
    return result


def save_card(store, mid, value):
    if store:
        with store._write_lock, store._connection() as db:
            row = db.execute("SELECT payload FROM scouting WHERE match_id=?", (mid,)).fetchone()
            if row:
                old = json.loads(row[0])
                if isinstance(old.get("winner"), dict):
                    if old.get("timestamp") and old["timestamp"] == value.get("timestamp"):
                        value["previous"] = old.get("previous")
                    else:
                        value["previous"] = {"winner":old["winner"], "timestamp":old.get("timestamp")}
            db.execute("INSERT OR REPLACE INTO scouting VALUES(?,?)",(mid,json.dumps(value)))
    return value


def batch(service, ids, report, stop):
    from . import native_batch

    items, errors = {}, {}
    progress = threading.Lock()

    def visit(index):
        if stop.is_set():
            return False
        mid = ids[index]
        try:
            result = service.simulate(mid, iterations=2000, seed=42)
            analysis = service.analysis_cached(mid) or {}
            card = result.get("card") or details(analysis, result["summary"])
            error = None
        except Exception as exc:
            error = str(exc)
        with progress:
            if error is not None:
                errors[mid] = error
            elif card:
                items[mid] = card
            done = len(items)+len(errors)
            report(done,len(ids),f"{done} de {len(ids)} · {len(errors)} errores")
        return not stop.is_set()

    if ids and not stop.is_set() and not native_batch.dispatch(len(ids), visit):
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="jornada") as pool:
            for _ in pool.map(visit, range(len(ids))):
                if stop.is_set():
                    break
    return dict(items=items,errors=errors,cancelled=stop.is_set())


def submit(service, ids):
    if not service.batch_lock.acquire(blocking=False):
        raise ValueError("Ya hay una jornada en análisis.")
    stop = service.batch_stop = threading.Event()

    def worker(report):
        try:
            return batch(service, ids, report, stop)
        finally:
            service.batch_lock.release()
    try:
        return service.jobs.submit("batch",worker)
    except Exception:
        service.batch_lock.release()
        raise


def match_ids(payload):
    raw = payload.get("ids")
    if not isinstance(raw, list) or any(type(x) not in (str, int) or not str(x).isdecimal() for x in raw):
        raise ValueError("Identificadores no válidos")
    ids = list(dict.fromkeys(int(x) for x in raw))
    if not ids or len(ids)>5000 or min(ids)<1 or max(ids)>2**63-1:
        raise ValueError("Selecciona entre 1 y 5000 encuentros.")
    return ids


def daily_backup(store):
    while True:
        try:
            backup(store)
        except (OSError, sqlite3.Error) as exc:
            import logging
            logging.warning("Error al respaldar el historial: %s", exc)
        time.sleep(3600)
