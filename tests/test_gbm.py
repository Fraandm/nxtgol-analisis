"""Regresiones del exportador y del motor NumPy."""

import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np

from sofascore import gbm, neural
from training import train_gbm


class ForestTests(unittest.TestCase):
    def test_single_batch_threshold_missing_and_offsets(self):
        threshold = 1.00000001
        tree = dict(
            feat=[0, 0, 0], thr=[threshold, 0, 0], leaf=[0, 1, 1],
            left=[1, 0, 0], right=[2, 0, 0], missing_left=[1, 0, 0],
            value=[0, 0.25, -0.5],
        )
        other = dict(tree, missing_left=[0, 0, 0])
        forest = dict(train_gbm._pack([tree, other]), baseline=0.5)
        x = np.array([[threshold], [np.nextafter(threshold, np.inf)], [np.nan]])
        expected = [1.0, -0.5, 0.25]
        np.testing.assert_array_equal(gbm._forest_raw(x, forest), expected)
        for row, value in zip(x, expected):
            self.assertEqual(gbm._forest_raw(row[None], forest)[0], value)
        self.assertEqual(gbm.predict_rates(x[:0], forest).size, 0)

    def test_temporal_boundaries(self):
        train = train_gbm.trainer
        july, october = map(train._parse_date, ("2026-07-01", "2026-10-01"))
        masks = train.temporal_split(np.array([july - 1, july, october - 1, october]))
        np.testing.assert_array_equal(np.sum(masks, axis=0), np.ones(4))
        np.testing.assert_array_equal(np.argmax(masks, axis=0), [0, 1, 1, 2])

    @unittest.skipUnless(neural.MODEL_PATH.exists(), "Sin modelo")
    def test_legacy_model_and_incomplete_forest(self):
        with np.load(neural.MODEL_PATH) as source:
            legacy = {k: source[k] for k in source.files if not k.startswith("gbm_")}
        with tempfile.TemporaryDirectory() as directory, patch.object(
            neural, "_MODEL_CACHE", {"mtime": None, "model": None}
        ), patch.object(neural, "MODEL_PATH", Path(directory) / "legacy.npz"):
            np.savez(neural.MODEL_PATH, **legacy)
            self.assertEqual(neural._load_model()["gbm_weight"], 0)
            neural._MODEL_CACHE["mtime"] = None
            np.savez(neural.MODEL_PATH, gbm_weight=0.5, **legacy)
            self.assertIsNone(neural._load_model())

    @unittest.skipUnless(find_spec("sklearn"), "scikit-learn opcional")
    def test_sklearn_parity(self):
        from sklearn.ensemble import HistGradientBoostingRegressor
        from threadpoolctl import threadpool_limits

        rng = np.random.default_rng(14)
        x = rng.normal(size=(300, 4))
        x[::7, 2] = np.nan
        y = rng.poisson(np.exp(x[:, 0]))
        with threadpool_limits(limits=1):
            model = HistGradientBoostingRegressor(
                loss="poisson", max_iter=12, random_state=0
            ).fit(x, y)
            forest = train_gbm.checked_export(model, x)
            np.testing.assert_allclose(
                [gbm._forest_raw(row[None], forest)[0] for row in x[:20]],
                np.log(model.predict(x[:20])), rtol=1e-10, atol=1e-12,
            )
