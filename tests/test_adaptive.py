import json
import unittest

import numpy as np

from sofascore import adaptive


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.model = {"global": {"weights": [1 / 6] * 6},
                      "leagues": {"17": {"weights": [1, 0, 0, 0, 0, 0]}}}
        self.raw = np.array([[.85, .10, .05], [.05, .10, .85], *[[.4, .2, .4]] * 4])

    def test_prior_for_known_and_unseen_leagues(self):
        prediction = adaptive.predict(np.stack([self.raw] * 2), np.zeros((2, 28)),
                                      [17, "other"], self.model)
        np.testing.assert_allclose(prediction, [self.raw[0], self.raw.mean(axis=0)])

    def test_learns_lineup_context_and_serializes(self):
        self.model["leagues"] = {}
        availability = np.resize([False, True], 160)
        x = np.zeros((160, 28))
        raw = np.repeat(self.raw[None], 160, axis=0)
        params = adaptive.fit(raw, x, ["training"] * 160, np.where(availability, 2, 0),
                              self.model, lineup_available=availability)
        self.model["adaptive"] = json.loads(json.dumps(params, allow_nan=False))
        prediction = adaptive.predict(raw[:2], x[:2], ["unseen"] * 2, self.model,
                                      lineup_available=availability[:2])
        np.testing.assert_array_equal(prediction.argmax(axis=1), [0, 2])
        np.testing.assert_allclose(prediction.sum(axis=1), 1)
        self.assertGreater(prediction[0, 0], .6)
        self.assertGreater(prediction[1, 2], .6)

    def test_learns_league_offsets(self):
        x = np.zeros((100, 28))
        raw = np.repeat(self.raw[None], 100, axis=0)
        leagues = ["A"] * 50 + ["B"] * 50
        self.model["adaptive"] = adaptive.fit(raw, x, leagues, np.repeat([0, 2], 50),
                                              self.model)
        prediction = adaptive.predict(raw[:3], x[:3], ["A", "B", "C"], self.model)
        np.testing.assert_array_equal(prediction[:2].argmax(axis=1), [0, 2])
        np.testing.assert_allclose(prediction[2], self.raw.mean(axis=0))
