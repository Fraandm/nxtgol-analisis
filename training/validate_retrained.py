"""Comparación externa de dos archivos NPZ. Ejecutar como módulo desde la raíz."""

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np

from sofascore import neural
from training import validate_weight as validation

CODES = ("B1", "D2", "E1", "E2", "E3", "F2", "G1", "I2", "N1", "P1", "SC0", "SP2", "T1")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    with patch.object(neural, "MODEL_PATH", path), patch.object(
        neural, "_MODEL_CACHE", {"mtime": None, "model": None}
    ):
        model = neural._load_model()
    if model is None or model["feature_names"] not in (neural.BASE_FEATURE_NAMES, neural.FEATURE_NAMES):
        raise ValueError(f"Modelo incompatible: {path}")
    cutoff = datetime.fromisoformat(validation.START).replace(tzinfo=timezone.utc).timestamp()
    if any(t >= cutoff for hist in model["elo_history"].values() for t, _ in hist):
        raise ValueError("Elo posterior al corte")
    return model


def evaluate(folder, code):
    models = [load(neural.MODEL_PATH), load(folder / "neural_model.npz")]
    path = folder / (code + ".csv")
    games = sorted(validation.fixtures(path), key=lambda pair: (pair[0], pair[1]["Time"]))
    keys = {(day, row["HomeTeam"], row["AwayTeam"]) for day, row in games}
    if len(keys) != len(games) or any(row["Div"] != code for _, row in games):
        raise ValueError(f"Duplicados o liga incorrecta: {code}")
    # Identificadores locales para no atribuir el Elo de otro equipo.
    names = sorted({name for _, home, away in keys for name in (home, away)})
    ids = {name: -i for i, name in enumerate(names, 1)}
    rows = []
    for day, analysis, actual in validation.replay(games, ids, -1):
        seed = 16122026 + 1000 * CODES.index(code) + len(rows)
        scores = [validation.score(model, analysis, actual, seed) for model in models]
        rows.append((code, day, scores))
    return rows, dict(validation.summary(rows), clubs=len(ids), sha256=digest(path))


def main(folder):
    prior = json.loads(Path(__file__).with_name("validation_20261215.json").read_text())
    if set(CODES).intersection(prior["leagues"]) or digest(neural.MODEL_PATH) != prior["model_sha256"]:
        raise ValueError("Verifica las competiciones y el modelo de referencia")
    last = max(json.loads(line)["date"][:10] for path in validation.DATA_PATHS
               for line in path.read_text(encoding="utf8").splitlines() if line.strip())
    if last >= validation.START:
        raise ValueError("El conjunto de desarrollo invade la reserva")
    paths = [neural.MODEL_PATH, folder / "neural_model.npz"]
    report = dict(start=validation.START, end=validation.END, development_end=last,
                  metrics=["MAE", "Brier 1X2", "log loss"], iterations=50000,
                  numpy=np.__version__, leagues={}, models=[
                      dict(sha256=digest(p), weight=load(p)["gbm_weight"]) for p in paths])
    rows = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = {code: pool.submit(evaluate, folder, code) for code in CODES}
        for code, job in jobs.items():
            subset, report["leagues"][code] = job.result()
            rows.extend(subset)
            print(code, len(subset), file=sys.stderr, flush=True)
    overall = report["overall"] = validation.summary(rows)
    report["promote"] = overall["interval95"][1][0] < 0 and max(overall["delta"][1:]) <= 0
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
