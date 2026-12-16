"""Entrena un gradient boosting (Poisson) y lo ensambla con la red neuronal.

Opcional y solo para entrenamiento: usa scikit-learn para ajustar dos bosques
de árboles (goles local y visitante) y después serializa los árboles como
arrays para que la inferencia en la app siga siendo NumPy puro.

Uso:
    python training/train_gbm.py

Salida: ``training/data/gbm_trees.npz`` y el modelo ``neural_model.npz`` con
los árboles incrustados (versión 1.3).
"""

from __future__ import annotations

import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TRAINING = ROOT / "training"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

from sofascore import gbm  # noqa: E402
import train_neural as trainer  # noqa: E402

MODEL_PATH = ROOT / "sofascore" / "models" / "neural_model.npz"
METRICS_PATH = TRAINING / "metrics.json"
OUTPUT = TRAINING / "data" / "gbm_trees.npz"
WEIGHT_STEPS = 21


def _mae(home: np.ndarray, away: np.ndarray, y: np.ndarray) -> Tuple[float, float]:
    return (
        float(np.mean(np.abs(y[:, 0] - home))),
        float(np.mean(np.abs(y[:, 1] - away))),
    )


def _pack(trees: List[Dict[str, np.ndarray]]) -> Dict[str, Any]:
    counts = np.array([len(t["feat"]) for t in trees], dtype=np.int32)
    offsets = np.concatenate([[0], np.cumsum(counts)]).astype(np.int32)
    return {
        "n_trees": np.int32(len(trees)),
        "offsets": offsets,
        "feat": np.concatenate([t["feat"] for t in trees]).astype(np.int32),
        "thr": np.concatenate([t["thr"] for t in trees]).astype(np.float64),
        "left": np.concatenate([t["left"] for t in trees]).astype(np.int32),
        "right": np.concatenate([t["right"] for t in trees]).astype(np.int32),
        "missing_left": np.concatenate([t["missing_left"] for t in trees]).astype(np.int8),
        "leaf": np.concatenate([t["leaf"] for t in trees]).astype(np.int8),
        "value": np.concatenate([t["value"] for t in trees]).astype(np.float64),
    }


def _export(model: Any) -> Tuple[float, List[Dict[str, np.ndarray]]]:
    baseline = float(np.asarray(model._baseline_prediction).ravel()[0])
    trees: List[Dict[str, np.ndarray]] = []
    for predictor_list in model._predictors:
        for tree in predictor_list:
            nodes = tree.nodes
            trees.append(
                {
                    "feat": nodes["feature_idx"].astype(np.int32),
                    "thr": nodes["num_threshold"].astype(np.float64),
                    "left": nodes["left"].astype(np.int32),
                    "right": nodes["right"].astype(np.int32),
                    "missing_left": nodes["missing_go_to_left"].astype(np.int8),
                    "leaf": nodes["is_leaf"].astype(np.int8),
                    "value": nodes["value"].astype(np.float64),
                }
            )
    return baseline, trees


def checked_export(model: Any, features: np.ndarray) -> Dict[str, Any]:
    """Verifica los árboles que usará la aplicación antes de publicarlos."""
    baseline, trees = _export(model)
    forest = dict(_pack(trees), baseline=np.float64(baseline))
    np.testing.assert_allclose(
        np.exp(gbm._forest_raw(features, forest)),
        model.predict(features),
        rtol=1e-10, atol=1e-12,
    )
    return forest


def main() -> int:
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
    except ImportError as exc:
        raise SystemExit("Instala scikit-learn para entrenar el GBM") from exc

    X, Y, timestamps, metadata = trainer.build_samples()
    ts = np.asarray(timestamps, dtype=np.int64)
    train_mask, val_mask, test_mask = trainer.temporal_split(ts)
    if not all(mask.any() for mask in (train_mask, val_mask, test_mask)):
        raise SystemExit("Partición temporal vacía")
    neural = trainer.neural
    model_nn = neural._load_model()
    if (model_nn is None or model_nn["feature_names"] != tuple(neural.FEATURE_NAMES)
            or model_nn["target_names"] != tuple(neural.TARGET_NAMES)):
        raise SystemExit("Entrena primero una red compatible con train_neural.py")
    Xtr, Ytr = X[train_mask], Y[train_mask]
    Xva, Yva = X[val_mask], Y[val_mask]

    def fit(y: np.ndarray) -> Any:
        return HistGradientBoostingRegressor(
            loss="poisson", max_iter=250, max_leaf_nodes=31,
            learning_rate=0.08, l2_regularization=1.0, random_state=0,
        ).fit(Xtr, y)

    print("Entrenando gradient boosting…", flush=True)
    model_home = fit(Ytr[:, 0])
    model_away = fit(Ytr[:, 1])

    # Peso del ensamble con la red neuronal (goles).
    packed_home = checked_export(model_home, Xva)
    packed_away = checked_export(model_away, Xva)

    def components(features: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        normalized = (features - model_nn["feature_mean"]) / np.maximum(
            model_nn["feature_std"], 1e-6
        )
        models = list(zip(model_nn["weights"], model_nn["biases"]))
        mlp = trainer.ensemble_rates(normalized, models)[:, :2]
        trees = np.column_stack([
            gbm.predict_rates(features, forest) for forest in (packed_home, packed_away)
        ])
        return mlp.astype(np.float64), trees.astype(np.float64)

    mlp, trees = components(Xva)
    best = None
    for index in range(WEIGHT_STEPS):
        weight = index / (WEIGHT_STEPS - 1)
        rates = np.clip((1 - weight) * mlp + weight * trees, 0.10, 5.0)
        home_mae, away_mae = _mae(rates[:, 0], rates[:, 1], Yva)
        if best is None or home_mae + away_mae < best[0]:
            best = (home_mae + away_mae, weight, home_mae, away_mae)
    _, weight, _, _ = best
    print(f"Peso del ensamble: {weight:.2f}", flush=True)

    mlp, trees = components(X[test_mask])
    rates = np.clip((1 - weight) * mlp + weight * trees, 0.10, 5.0)
    errors = np.abs(rates - Y[test_mask, :2])
    national = np.asarray(metadata["national"], dtype=bool)[test_mask]
    arrays: Dict[str, Any] = {"gbm_weight": np.float64(weight)}
    for prefix, packed in (("gbm_home", packed_home), ("gbm_away", packed_away)):
        for key, value in packed.items():
            arrays[f"{prefix}_{key}"] = value

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUTPUT, **arrays)

    with np.load(MODEL_PATH, allow_pickle=False) as payload:
        merged = {key: payload[key] for key in payload.files}
    merged.update(arrays)
    merged["version"] = np.asarray("1.3")
    metrics = json.loads(str(merged["metrics_json"]))
    metrics["gbm_weight"] = round(weight, 3)
    metrics["test_mae_ensemble_goals"] = errors.mean(axis=0).round(4).tolist()
    metrics["gbm_test_groups"] = {
        group: {
            "count": int(mask.sum()),
            "mae": errors[mask].mean(axis=0).round(4).tolist() if mask.any() else None,
        }
        for group, mask in (("clubs", ~national), ("national", national))
    }
    metrics["model_version"] = "1.3"
    merged["metrics_json"] = np.asarray(json.dumps(metrics, ensure_ascii=False))
    # Evitar que una escritura interrumpida deje inutilizable el modelo.
    with TemporaryDirectory(dir=MODEL_PATH.parent) as directory:
        candidate = Path(directory) / MODEL_PATH.name
        np.savez_compressed(candidate, **merged)
        candidate.replace(MODEL_PATH)
    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Modelo actualizado a 1.3 en {MODEL_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
