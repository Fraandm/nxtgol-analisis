"""Mide la estabilidad numérica del 1X2. No usa los resultados como etiquetas."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np

from sofascore import goal_distribution, simulation
from sofascore.storage import default_history_path


def analyses(path):
    """Un análisis por partido. No se escriben predicciones ni se consulta la red."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for (payload,) in db.execute("""
            SELECT payload FROM analyses
            WHERE id IN (SELECT max(id) FROM analyses WHERE match_id IS NOT NULL GROUP BY match_id)
            ORDER BY match_id
        """):
            data = json.loads(payload)
            # Comparar la misma tarea de cálculo a 90 minutos, incluso en históricos.
            data.pop("actual", None)
            yield data


def compare(rows, iterations=1000, seeds=10):
    sampled, integrated = [], []
    changed = 0
    for data in rows:
        model = simulation.build_model(data)
        # Misma distribución con más nodos para medir convergencia numérica.
        j = goal_distribution.joint_scores(model, 1, tempo_order=24, beta_order=16)
        reference = np.array([np.tril(j, -1).sum(), j.trace(), np.triu(j, 1).sum()])
        leaders = set()
        baseline = None
        for seed in range(seeds):
            result = simulation.run_simulation(data, iterations, seed)
            diff = result.samples["home_goals"] - result.samples["away_goals"]
            old = np.round([(diff > 0).mean(), (diff == 0).mean(), (diff < 0).mean()], 4)
            leaders.add(int(old.argmax()))
            sampled.append(abs(old - reference))
            winner = result.summary()["probabilities"]["winner"]
            if baseline is not None and winner != baseline:
                raise AssertionError("El 1X2 integrado varió al cambiar la semilla.")
            baseline = winner
        changed += len(leaders) > 1
        integrated.append(abs(np.array([baseline[k] for k in ("home", "draw", "away")]) - reference))
    if not integrated:
        raise ValueError("No hay análisis guardados.")
    return dict(partidos=len(integrated), semillas=seeds, iteraciones=iterations,
                favorito_variable_muestreo=changed,
                error_medio_muestreo_pp=float(np.mean(sampled) * 100),
                error_medio_integrado_pp=float(np.mean(integrated) * 100))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=default_history_path())
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--seeds", type=int, default=10)
    args = parser.parse_args()
    if args.seeds < 2:
        parser.error("Se necesitan al menos dos semillas.")
    print(json.dumps(compare(analyses(args.db), args.iterations, args.seeds), indent=2))
