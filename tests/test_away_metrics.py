import json
import unittest

import numpy as np

from training.away_metrics import compare, report


class AwayMetricsTests(unittest.TestCase):
    def test_reports_away_classification_and_probability_metrics(self):
        y = np.array([2, 2, 2, 0, 1])
        scores = np.array([
            [.3, .3, .4],
            [.5, .3, .2],
            [.4, .2, .4],
            [.2, .1, .7],
            [.2, .6, .2],
        ])

        result = report(y, scores)

        self.assertEqual((result["n"], result["support"], result["selections"]), (5, 3, 2))
        self.assertEqual(result["true_positives"], 1)
        self.assertEqual(result["precision"], .5)
        self.assertAlmostEqual(result["recall"], 1 / 3)
        self.assertAlmostEqual(result["f1"], .4)
        self.assertAlmostEqual(result["brier"], .378)
        self.assertAlmostEqual(result["bias"], -.22)
        json.dumps(result, allow_nan=False)

    def test_handles_no_away_wins_or_selections(self):
        result = report([0, 1], [[.8, .1, .1], [.1, .8, .1]])
        for metric in ("precision", "recall", "f1"):
            self.assertEqual(result[metric], 0)

    def test_compares_models_on_the_same_outcomes(self):
        result = compare([2], [[.6, .1, .3]], [[.2, .1, .7]])
        self.assertEqual(result["delta"]["support"], 0)
        self.assertEqual(result["delta"]["selections"], 1)
        self.assertEqual(result["delta"]["recall"], 1)
        self.assertAlmostEqual(result["delta"]["brier"], -.4)
        self.assertAlmostEqual(result["delta"]["bias"], .4)
        json.dumps(result, allow_nan=False)

    def test_rejects_invalid_inputs(self):
        for outcomes, scores in (
            ([], np.empty((0, 3))),
            ([3], [[.2, .3, .5]]),
            ([2], [[.2, .8]]),
            ([2], [[.2, .3, .7]]),
            ([2], [[-.1, .3, .8]]),
            ([2], [[.2, np.nan, .8]]),
        ):
            with self.subTest(outcomes=outcomes, scores=scores):
                with self.assertRaises(ValueError):
                    report(outcomes, scores)
