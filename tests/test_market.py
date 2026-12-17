import tempfile
import unittest
from pathlib import Path
import numpy as np
from sofascore.market import implied, signals, predict
from training.forward_market import record, season
from training.train_market import price
from training.validate_market import params


class MarketTests(unittest.TestCase):
    def test_margin(self):
        self.assertAlmostEqual(implied([2, 3, 4]).sum(), 1)
        np.testing.assert_allclose(implied([2, 3, 4]), implied([4, 6, 8]))
        for odds in ([1, 2, 3], [2, float("nan"), 4], [float("inf"), 4, 5], [3, 2]):
            with self.assertRaises(ValueError):
                signals(odds)

    def test_closing_and_outcome_ignored(self):
        r = dict(AvgH=2, AvgD=3, AvgA=4, AvgCH=10, AvgCD=15, AvgCA=1.2, FTR="H")
        self.assertEqual(price(r, "HDA"), [2, 3, 4])
        del r["AvgH"]
        self.assertIsNone(price(r, "HDA"))

    def test_probability(self):
        logp, x = signals([2.95, 3.57, 2.17], [1.66, 2.1])
        p = predict(logp, x, params()["market"]["weights"])
        np.testing.assert_allclose(p, [0.30282699, 0.26080911, 0.4363639], atol=1e-7)
        self.assertAlmostEqual(sum(p), 1)

    def test_freeze(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            self.assertFalse(
                record(target, dict(fixture=("1999-01-01", "A", "B", "C")))
            )
            item = dict(fixture=("2999-01-01", "A", "B", "C"))
            self.assertTrue(record(target, item))
            self.assertFalse(record(target, dict(item, changed=True)))
            self.assertNotIn("changed", next(target.glob("*.json")).read_text())

    def test_season(self):
        self.assertEqual(season("2027-01-01"), "2627")
        self.assertEqual(season("2026-08-01"), "2627")
