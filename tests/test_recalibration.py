"""Pruebas sin acceso a red de fuerza relativa y recalibración de 1X2."""

import unittest

import numpy as np

from sofascore.strength import strength
from training.validate_recalibration import evaluate, fit, predict


class RecalibrationTests(unittest.TestCase):
    def test_pre_match_ratings(self):
        def fixture(day, away, goals):
            return day, dict(HomeTeam="A", AwayTeam=away, FTHG=goals, FTAG=0)

        games = [fixture("02", "B", 0), fixture("01", "B", 3), fixture("01", "C", 1)]
        result = strength(games)
        self.assertEqual(result["01", "A", "C"], 0)
        self.assertGreater(result["02", "A", "B"], 0)
        self.assertEqual(result, strength([fixture("02", "B", 8)] + games[1:]))
        with self.assertRaises(ValueError):
            strength(games + games)

    def test_symmetric_elo_and_normalization(self):
        rows = [dict(probs=[.35, .3, .35], gap=x) for x in (1, -1)]
        p = predict(rows, np.array([0, 0, .4]))
        np.testing.assert_allclose(p.sum(axis=1), 1)
        np.testing.assert_allclose(p[0], p[1, ::-1])
        self.assertGreater(p[0, 0], p[0, 2])

    def test_regularized_draw_correction(self):
        rows = [dict(probs=[.3, .4, .3], gap=0, outcome=i % 2 * 2) for i in range(20)]
        self.assertLess(fit(rows, 1)[0], 0)

    def test_reject_overlap(self):
        with self.assertRaises(ValueError):
            evaluate([dict(day="01", code="A")], [dict(day="01", code="B")])
        with self.assertRaises(ValueError):
            evaluate([dict(day="01", code="A")], [dict(day="02", code="A")])
