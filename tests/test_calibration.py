"""Pruebas de variables de forma y calibración."""

import unittest

import numpy as np

from sofascore import neural
from sofascore.calibration import calibration


class CalibrationTests(unittest.TestCase):
    def test_perfect_and_boundaries(self):
        report = calibration(np.eye(3), [0, 1, 2])
        self.assertEqual(report["macro_ece"], 0)
        self.assertEqual(report["home"]["bins"][-1]["upper"], 1)
        report = calibration([[.2, .4, .4]], [0])
        self.assertEqual(report["home"]["bins"][0]["lower"], .2)
        self.assertAlmostEqual(report["home"]["ece"], .8)

    def test_invalid(self):
        for p, y in [([[1, 1, 0]], [0]), ([[1, 0, 0]], [-1]), ([], [])]:
            with self.assertRaises(ValueError):
                calibration(p, y)

    def test_missing_and_recency(self):
        self.assertEqual(neural._recent_form([{"xg_for": 3}]), [0, .5, .5, 0, 0])
        win = dict(goals_for=2, goals_against=0, shots=20, shots_against=1)
        loss = dict(goals_for=0, goals_against=2, shots=1, shots_against=20)
        form = neural._recent_form([win, loss])
        self.assertGreater(form[0], 0)
        self.assertGreater(form[1], .5)
        self.assertLess(neural._recent_form([loss, win])[0], 0)
        self.assertEqual(neural._recent_form([win]*10 + [loss]), neural._recent_form([win]*10))

    def test_legacy_vector(self):
        old = neural.build_feature_vector([], [], {}, {}, include_form=False)
        new = neural.build_feature_vector([], [], {}, {})
        self.assertEqual(len(old), 150)
        self.assertEqual(len(new), 160)
        np.testing.assert_array_equal(old, new[:150])
