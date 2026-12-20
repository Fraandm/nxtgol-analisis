"""Read-only progress projection. Never import the training pipeline or return scores."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time


def scheduled_tasks():
    if os.name != "nt":
        return []
    script = """
    $ErrorActionPreference='Stop'
    $s=New-Object -ComObject Schedule.Service
    $s.Connect()
    $folder=$s.GetFolder('\')
    foreach ($id in 'Prospectiva-Adaptativa','Contexto-Prepartido') {
      try {
        $t=$folder.GetTask("NxtGol-$id")
        $next=([DateTimeOffset]$t.NextRunTime).ToUnixTimeSeconds()
        "$id,$($t.State),$($t.LastTaskResult),$next"
      } catch { "$id,0,0,0" }
    }
    """
    try:
        lines = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=5, stderr=subprocess.DEVNULL
        ).decode("ascii").splitlines()
        tasks = []
        for line in lines:
            name, state, last, stamp = line.split(",")
            status = {"1":"disabled", "3":"ready", "4":"running"}.get(state, "unknown")
            if status == "ready" and int(last) not in (0, 267011):
                status = "error"
            tasks.append(dict(name="Captura y resultados" if name.startswith("Prospectiva")
                              else "Contexto previo", state=status,
                              next=int(stamp) if int(stamp) > time.time() else None))
        return tasks
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def project(db):
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    digest, model = db.execute("SELECT digest,model FROM protocol WHERE id=1").fetchone()
    integrity = hashlib.sha256(model).hexdigest() == digest
    version = json.loads(model).get("version") if integrity else None
    registered, registered_days, registered_leagues = db.execute("""
        SELECT count(*),count(distinct kickoff/86400),count(distinct league) FROM fixtures
    """).fetchone()
    eligible, base, candidate, verified, paired, days, leagues, last = db.execute("""
        SELECT count(*), count(p.base),count(p.candidate),
          count(CASE WHEN p.base IS NOT NULL THEN r.id END),
          count(CASE WHEN p.candidate IS NOT NULL AND p.base IS NOT NULL THEN r.id END),
          count(DISTINCT CASE WHEN r.id IS NOT NULL AND p.candidate IS NOT NULL
            AND p.base IS NOT NULL THEN f.kickoff/86400 END),
          count(DISTINCT CASE WHEN r.id IS NOT NULL AND p.candidate IS NOT NULL
            AND p.base IS NOT NULL THEN f.league END), max(p.created)
        FROM fixtures f LEFT JOIN predictions p ON f.id=p.id AND p.created>=f.registered
          AND p.created<f.kickoff LEFT JOIN results r ON f.id=r.id
        WHERE NOT EXISTS(SELECT 1 FROM voided WHERE id=f.id)
    """).fetchone()
    upcoming = [dict(day=d, count=n) for d,n in db.execute("""
        SELECT date(kickoff,'unixepoch'),count(*) FROM fixtures f
        WHERE kickoff>? AND NOT EXISTS(SELECT 1 FROM voided WHERE id=f.id)
        GROUP BY 1 ORDER BY 1 LIMIT 7""", (time.time(),))]
    incomplete = [d for d, in db.execute("""SELECT day FROM schedules
        GROUP BY day HAVING MAX(failures='[]')=0 ORDER BY day""")]
    context = {phase: dict(saved=n, errors=errors, confirmed=confirmed)
               for phase,n,errors,confirmed in db.execute("""
        SELECT phase,count(*),count(json_extract(payload,'$.error')),
        sum(coalesce(json_extract(payload,'$.lineup.confirmed'),0))
        FROM prematch_context GROUP BY phase""")}
    return dict(available=True, registered=registered, registered_days=registered_days,
                registered_leagues=registered_leagues, eligible=eligible, baseline=base,
                candidate=candidate, verified=verified, paired=paired, minimum=500,
                days=days, leagues=leagues, last_capture=last, context=context,
                version=version, integrity=integrity, upcoming=upcoming,
                exclusions=dict(db.execute("SELECT reason,count(*) FROM voided GROUP BY reason")),
                incomplete_schedule_days=incomplete,
                closed=bool(db.execute("SELECT 1 FROM learning WHERE id=1").fetchone()))


def status(path=None):
    if path is None:
        path = os.environ.get("NXTGOL_VALIDATION_DB")
        if not path and not getattr(sys, "frozen", False):
            path = Path(__file__).resolve().parents[1]/"training/data/prospective_adaptive.db"
    if not path or not Path(path).is_file():
        return {"available": False}
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",
                                     uri=True, timeout=1)) as db:
            result = project(db)
        result["tasks"] = scheduled_tasks()
        return result
    except (sqlite3.Error, OSError, TypeError, ValueError, AttributeError):
        return {"available": False}
