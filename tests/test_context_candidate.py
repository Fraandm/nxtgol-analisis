import unittest

import numpy as np

from training.context_candidate import fit, predict
from tests.test_context_features import payload


class ContextCandidateTests(unittest.TestCase):
    def test_learns_direction_without_changing_unavailable_matches(self):
        home, away = payload(), payload()
        lineup = away["lineup"]
        lineup["home"], lineup["away"] = lineup["away"], lineup["home"]
        base = np.full((600, 3), 1/3)
        fitted = fit(base, [home, away, {}]*200, np.tile([0, 2, 1], 200))
        result = predict(base[:3], [home, away, {}], fitted)
        self.assertEqual(result[:2].argmax(1).tolist(), [0, 2])
        np.testing.assert_array_equal(result[2], base[2])
        np.testing.assert_allclose(result.sum(1), 1.)
        self.assertTrue(np.all(result > 0))
        self.assertLessEqual(np.max(result / base[:3]), np.exp(.5))
        fitted["names"].reverse()
        with self.assertRaises(ValueError):
            predict(base[:1], [home], fitted)
