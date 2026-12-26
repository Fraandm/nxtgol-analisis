import unittest
from unittest.mock import patch

import numpy as np

from training.context_scoring import score


class ContextScoringTests(unittest.TestCase):
    def setUp(self):
        self.payload = {"schema": 1, "x": [float(i) for i in range(28)]}
        self.model = {"context_trial": {"residual": {"marker": "residual"}}}
        self.league = "Synthetic league"

    def test_scores_original_and_contextual_probabilities(self):
        raw = object()
        control = np.array([[0.45, 0.30, 0.25]])
        candidate = np.array([[0.40, 0.35, 0.25]])
        with patch("sofascore.ensemble.components", return_value=raw) as components, \
             patch("sofascore.ensemble.combine", return_value=control) as combine, \
             patch("training.context_candidate.predict", return_value=candidate) as predict:
            result = score(self.payload, self.model, self.league)

        self.assertEqual(result, {"control": [0.45, 0.30, 0.25],
                                  "candidate": [0.40, 0.35, 0.25]})
        x, model = components.call_args.args
        np.testing.assert_array_equal(x, [self.payload["x"]])
        self.assertIs(model, self.model)
        actual_raw, actual_x, leagues, model = combine.call_args.args
        self.assertIs(actual_raw, raw)
        np.testing.assert_array_equal(actual_x, x)
        self.assertEqual(leagues, [self.league])
        self.assertIs(model, self.model)
        base, contexts, residual = predict.call_args.args
        np.testing.assert_array_equal(base, control)
        self.assertEqual(contexts, [self.payload])
        self.assertIs(residual, self.model["context_trial"]["residual"])

    def test_rejects_invalid_payloads(self):
        for payload in ({}, {"schema": 2, "x": [1]}, {"schema": 1},
                        {"schema": 1, "x": []}, {"schema": 1, "x": [float("nan")]},
                        {"schema": 1, "x": ["invalid"]},
                        {"schema": 1, "x": [1], "error": "unavailable"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                score(payload, self.model, self.league)

    def test_rejects_nonfinite_probabilities(self):
        valid = np.array([[0.45, 0.30, 0.25]])
        for control, candidate in ((np.array([[float("nan"), 0.3, 0.25]]), valid),
                                   (valid, np.array([[0.4, float("inf"), 0.25]]))):
            with self.subTest(control=control, candidate=candidate), \
                 patch("sofascore.ensemble.components", return_value=object()), \
                 patch("sofascore.ensemble.combine", return_value=control), \
                 patch("training.context_candidate.predict", return_value=candidate), \
                 self.assertRaises(ValueError):
                score(self.payload, self.model, self.league)
