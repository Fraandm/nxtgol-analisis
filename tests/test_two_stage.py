import json
import unittest
from importlib.util import find_spec

import numpy as np

from training import check_two_stage as replay, strength_specialist as model


class StrengthTests(unittest.TestCase):
    def test_same_day_never_crosses_boundaries(self):
        dates = np.repeat(np.arange(100), 7)
        masks = replay.split(dates, 80)
        np.testing.assert_array_equal(np.sum(masks, axis=0), 1)
        for first, second in zip(masks, masks[1:]):
            self.assertLess(dates[first].max(), dates[second].min())
        with self.assertRaises(ValueError):
            replay.split(dates[::-1], 80)

    def test_decisive_probability_is_conditional(self):
        x = np.zeros((1, 28))
        draw, winner = model._design(x)
        params = dict(draw=dict(weights=[0.]*draw.shape[1], intercept=np.log(1/3)),
                      away=dict(weights=[0.]*winner.shape[1], intercept=np.log(2)))
        np.testing.assert_allclose(model.predict(x, params), [[.25, .25, .5]])
        with self.assertRaises(ValueError):
            model.predict(x[:, :-1], params)

    def test_draw_adjustment_preserves_decisive_odds_and_skips_small_samples(self):
        p = np.tile([[.5, .2, .3], [.4, .3, .3]], (200, 1))
        y = np.tile([0, 1], 200)
        small = model.draw_calibration(p[:50], y[:50])
        np.testing.assert_array_equal(p, model.calibrate_draw(p, small))
        adjusted = model.calibrate_draw(p, model.draw_calibration(p, y))
        self.assertGreater(adjusted[1,1], p[1,1])
        np.testing.assert_allclose(adjusted.sum(axis=1), 1.)
        np.testing.assert_allclose(adjusted[:,0]/adjusted[:,2], p[:,0]/p[:,2])

    def test_calibration_counts_draws_even_when_not_selected(self):
        p = np.array([[.4, .3, .3], [.5, .25, .25], [.1, .1, .8]])
        y = np.array([1, 1, 2])
        report = replay.paired(np.arange(3), y, p, p)["control"]
        self.assertEqual(report["draws_selected"], 0)
        self.assertEqual(report["draws"]["actual"], 2)
        self.assertEqual(sum(b["n"] for b in report["draws"]["bands"].values()), 3)

    @unittest.skipUnless(find_spec("sklearn"), "Requiere las dependencias de entrenamiento")
    def test_fit_roundtrip_and_missing_classes(self):
        x = np.zeros((90,28))
        x[:,18] = np.tile([250, 0, -250], 30)
        for y in (np.tile([0,1,2],30), np.ones(90), np.zeros(90)):
            p = model.predict(x, json.loads(json.dumps(model.fit(x,y), allow_nan=False)))
            self.assertTrue(np.all(p > 0))
            np.testing.assert_allclose(p.sum(axis=1), 1.)
            np.testing.assert_array_equal(p.argmax(axis=1), y)
