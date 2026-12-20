"""Integración temporal de la mezcla adaptativa con componentes sintéticos."""

import json
import unittest

import numpy as np

from sofascore import ensemble
from training.train_ensemble import adapt, predict


class AdaptiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.dates = np.repeat(np.arange(12), 25)
        self.x = rng.uniform(0.1, 1.8, (len(self.dates), 28))
        self.x[:, 18] = rng.normal(0, 150, len(self.dates))
        self.x[::3, 19:22] = 0
        self.leagues = np.resize(["7", "8", "unknown"], len(self.dates))
        self.y = np.resize([1, 0, 1, 2, 1], len(self.dates))
        self.tune = self.dates < 3
        self.calibration = (self.dates >= 3) & (self.dates < 10)

    def model(self):
        return {
            "nn": [[np.zeros((28, 3)).tolist()], [[0.2, 0, -0.2]]],
            "mean": [0] * 28,
            "std": [1] * 28,
            "trees": [{"tests": [[18, 0]], "leaves": [[0, 0.1, 0.3], [0.3, 0.1, 0]]}],
            "bayes": [np.zeros((3, 28)).tolist(), np.ones((3, 28)).tolist(), [0.4, 0.3, 0.3]],
            "global": {"weights": [0.2] * 5, "correction": [1, 1, 1]},
            "leagues": {"7": {"weights": [0.1, 0.2, 0.3, 0.2, 0.2], "correction": [0.9, 1.1, 1]}},
        }

    def adapt_model(self, model, *, y=None, calibration=None):
        raw = ensemble.components(self.x, model)
        return adapt(
            model, raw, self.x, self.y if y is None else y, self.leagues,
            self.tune, self.calibration if calibration is None else calibration, self.dates,
        )

    def test_batch_and_single_prediction_after_json_round_trip(self):
        model = self.model()
        fitted, _ = self.adapt_model(model)
        restored = json.loads(json.dumps(model, allow_nan=False))
        raw = ensemble.components(self.x, restored)
        np.testing.assert_allclose(ensemble.combine(raw, self.x, self.leagues, restored), fitted)
        np.testing.assert_allclose(predict(restored, self.x, self.leagues), fitted)
        np.testing.assert_allclose(fitted.sum(axis=1), 1)
        for row in (0, 1, 2, 297):
            sample = slice(row, row + 1)
            np.testing.assert_allclose(
                predict(restored, self.x[sample], self.leagues[sample]), fitted[sample],
            )

    def test_confidence_days_and_future_results_do_not_fit_parameters(self):
        model = self.model()
        p, confidence = self.adapt_model(model)
        np.testing.assert_array_equal(confidence, self.calibration & (self.dates >= 6))
        self.assertGreater(model["calibration_weight"], 0)
        self.assertNotEqual(model["calibrator"]["draw_bias"], 0)
        changed_y = self.y.copy()
        excluded = confidence | (self.dates >= 10)
        changed_y[excluded] = (changed_y[excluded] + 1) % 3
        refit = self.model()
        other_p, other_confidence = self.adapt_model(refit, y=changed_y)
        self.assertEqual(refit["adaptive"], model["adaptive"])
        self.assertEqual(refit["calibrator"], model["calibrator"])
        np.testing.assert_array_equal(other_confidence, confidence)
        np.testing.assert_allclose(other_p, p)

    def test_refit_ignores_previous_calibration(self):
        model = self.model()
        p, _ = self.adapt_model(model)
        refitted, _ = self.adapt_model(model)
        np.testing.assert_allclose(refitted, p, rtol=0, atol=1e-12)

    def test_empty_calibration_and_prediction(self):
        model = self.model()
        self.adapt_model(model)
        p, confidence = self.adapt_model(model, calibration=np.zeros_like(self.calibration))
        self.assertFalse(confidence.any())
        self.assertEqual(p.shape, (len(self.x), 3))
        self.assertEqual(model.get("calibration_weight", 0), 0)
        for candidate in (self.model(), model):
            self.assertEqual(predict(candidate, self.x[:0], self.leagues[:0]).shape, (0, 3))
