import os
from unittest.mock import patch
import unittest
from sofascore import cup, simulation
from test_volume import example


def sample():
    d = example()
    d["match"]["tournament"].update(name="EFL Cup", category="England", id=21)
    for side, t in zip(("home", "away"), ("League One", "Premier League")):
        for r in d["teams"][side]["matches"]:
            r.update(tournament=t, date="2026-11-01")
    return d


class CupTests(unittest.TestCase):
    def test_tiers(self):
        d = sample()
        p = cup.forecast(d)
        self.assertEqual(p["cup_tiers"], ["League One", "Premier League"])
        self.assertGreater(p["winner"]["away"], p["winner"]["home"])
        self.assertAlmostEqual(sum(p["winner"].values()), 1)
        d["teams"]["home"]["matches"][0]["tournament"] = "League Two"
        self.assertIsNone(cup.forecast(d))

    def test_guard(self):
        for day in ["2026-05-01", "2027-01-01", None]:
            d = sample()
            for r in d["teams"]["home"]["matches"]:
                r["date"] = day
            self.assertIsNone(cup.forecast(d))
        d = sample()
        d["match"]["tournament"]["category"] = "Scotland"
        self.assertIsNone(cup.forecast(d))
        d = sample()
        d["match"]["status_type"] = "inprogress"
        self.assertIsNone(cup.forecast(d))

    def test_comparison_only(self):
        d = sample()
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            s = simulation.simulate_match(d, 1000, 7)
            self.assertEqual(s["experimental_1x2"], cup.forecast(d))
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
            base = simulation.simulate_match(d, 1000, 7)
            self.assertNotIn("experimental_1x2", base)
            self.assertEqual(s["probabilities"], base["probabilities"])
