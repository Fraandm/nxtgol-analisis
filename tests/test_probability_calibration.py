import json
import unittest

import numpy as np

from sofascore.probability_calibration import fit, predict


class ProbabilityCalibrationTests(unittest.TestCase):
    def test_learns_temperature_and_biases_on_synthetic_matches(self):
        rng = np.random.default_rng(139)
        p = rng.dirichlet([3, 3, 3], size=8000)
        target = predict(p, {"temperature": 1.6, "draw_bias": 0.65, "away_bias": -0.4})
        y = (rng.random(len(p))[:, None] > target.cumsum(axis=1)[:, :2]).sum(axis=1)
        params = json.loads(json.dumps(fit(p[:4000], y[:4000])))
        self.assertGreater(params["temperature"], 1)
        self.assertGreater(params["draw_bias"], 0)
        self.assertLess(params["away_bias"], 0)
        held_out = p[4000:]
        calibrated = predict(held_out, params)
        np.testing.assert_allclose(calibrated.sum(axis=1), 1)
        rows = np.arange(len(held_out))
        self.assertLess(
            -np.log(calibrated[rows, y[4000:]]).mean(),
            -np.log(held_out[rows, y[4000:]]).mean(),
        )

    def test_identity_with_small_sample_or_missing_outcome(self):
        for y in (np.array([], dtype=int), np.arange(30) % 3, np.arange(90) % 2):
            p = np.tile([0.7, 0.3, 0], (len(y), 1))
            calibrated = predict(p, fit(p, y))
            self.assertEqual(calibrated.shape, (len(y), 3))
            np.testing.assert_array_equal(calibrated, p)

    def test_rejects_invalid_probabilities_or_outcomes(self):
        for p in ([0.3, 0.3, 0.4], [[0.5, 0.5]], [[0.4, 0.4, 0.4]], [[np.nan, 0.5, 0.5]]):
            with self.subTest(p=p), self.assertRaises(ValueError):
                fit(p, [0])
        with self.assertRaises(ValueError):
            fit([[0.3, 0.3, 0.4]], [3])
