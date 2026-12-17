import os
import unittest
from unittest.mock import patch
from sofascore import continental, simulation
from test_volume import example


def european():
    d = example()
    d["match"]["tournament"]["id"] = 679
    for side, tid in [("home", 17), ("away", -1)]:
        t = d["teams"][side]
        t["matches"] = t["matches"][:3]
        for r in t["matches"]:
            r["tournament_id"] = tid
    return d


class ContinentalTests(unittest.TestCase):
    def test_auxiliary(self):
        d = european()
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            s = simulation.simulate_match(d, 1000, 42)
            self.assertTrue(s["experimental_1x2"]["continental"])
            self.assertAlmostEqual(sum(s["experimental_1x2"]["winner"].values()), 1)
            vol = s["experimental_volume"]
            self.assertTrue(vol["continental"])
            self.assertNotIn("fouls", vol["over"])
            for k, v in vol["over"].items():
                a, b, c = v.values()
                self.assertTrue(1 >= a >= b >= c >= 0)
            for t in d["teams"].values():
                t["matches"] *= 2
            s = simulation.simulate_match(d, 1000, 42)
            self.assertNotIn("continental", s["experimental_volume"])

    def test_other_competitions(self):
        d = european()
        for tid in (7, 17, None):
            d["match"]["tournament"]["id"] = tid
            self.assertEqual(continental.forecast(d, {}), (None, None))
        d = european()
        d["actual"] = {"status": "live"}
        self.assertEqual(continental.forecast(d, {}), (None, None))
