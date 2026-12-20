"""Compact local diagnostics. Never imports the application or starts jobs."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import subprocess


ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"AGENTS.md": 550, "memory/INDEX.md": 150, "memory/STATE.md": 300,
          "memory/TASKS.md": 300}


def git(root, *args):
    return subprocess.run(["git", "--no-optional-locks", *args], cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace", timeout=12, check=True).stdout.strip()


def context(root):
    sizes = {}
    for name in LIMITS:
        path = root / name
        if path.is_file():
            # Approximate prose only. This is not a tokenizer or quota meter.
            sizes[name] = (len(path.read_text(encoding="utf-8-sig")) + 2) // 3
    startup = list(LIMITS)[:3]
    missing = [Path(k).stem for k in LIMITS if k not in sizes]
    excess = [Path(k).stem for k, n in sizes.items() if n > LIMITS[k]]
    total = sum(sizes[k] for k in startup) if all(k in sizes for k in startup) else None
    return sizes, total, missing, excess


def snapshot(root):
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    head = git(root, "rev-parse", "--short", "HEAD")
    try:
        ahead, behind = git(root, "rev-list", "--left-right", "--count", "HEAD...@{upstream}").split()
        tracking = f"+{ahead}/-{behind} frente al seguimiento local"
    except subprocess.CalledProcessError:
        tracking = "sin seguimiento"
    version = "desconocida"
    try:
        config = json.loads((root / "src-tauri/tauri.conf.json").read_bytes())
        version = str(config["version"])[:30]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    preview = root / "dist/preview/NxtGol-Preview.exe"
    stamp = datetime.fromtimestamp(preview.stat().st_mtime).isoformat(timespec="minutes") if preview.is_file() else "ausente"
    sizes, total, missing, excess = context(root)
    lines = [f"Git {branch[:60]} · {head} · {tracking}",
             f"Versión configurada {version} · Preview local {stamp}",
             "Tokens estimados " + " · ".join(f"{Path(k).stem} {v}" for k,v in sizes.items())]
    if total is not None:
        lines.append(f"Inicio estimado {total}/1000" + (" · revisar" if total >= 1000 else ""))
    if missing:
        lines.append("Faltan " + ", ".join(missing))
    if excess:
        lines.append("Revisar extensión de " + ", ".join(excess))
    return lines


def validation(path):
    if not path.is_file():
        return "Reserva local ausente"
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            total, captured, pairs, days, leagues = db.execute("""
                WITH eligible AS (
                    SELECT f.kickoff,f.league,p.candidate IS NOT NULL AND p.base IS NOT NULL AS paired,
                        r.id IS NOT NULL AS verified
                    FROM fixtures f LEFT JOIN predictions p ON p.id=f.id
                        AND p.created>=f.registered AND p.created<f.kickoff
                    LEFT JOIN results r ON r.id=f.id
                    WHERE NOT EXISTS (SELECT 1 FROM voided WHERE id=f.id))
                SELECT count(*),count(*) FILTER(WHERE paired),
                    count(*) FILTER(WHERE paired AND verified),
                    count(DISTINCT CAST(kickoff/86400 AS INTEGER)) FILTER(WHERE paired AND verified),
                    count(DISTINCT league) FILTER(WHERE paired AND verified) FROM eligible
            """).fetchone()
        return (f"Reserva · {total} elegibles · {captured} pares guardados · "
                f"{pairs}/500 verificados · {days}/10 días UTC · {leagues}/2 competiciones")
    except sqlite3.Error:
        return "Reserva no consultable en modo de solo lectura"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validation", action="store_true", help="Solo recuentos locales, sin marcadores")
    args = parser.parse_args()
    lines = snapshot(ROOT)
    changes = git(ROOT, "status", "--porcelain", "--untracked-files=normal", "--", ".",
                  ":(exclude)memory", ":(exclude).opencode").splitlines()
    lines.append(f"Entradas Git pendientes fuera de la bóveda y .opencode: {len(changes)}")
    if args.validation:
        lines.append(validation(ROOT / "training/data/prospective_adaptive.db"))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
