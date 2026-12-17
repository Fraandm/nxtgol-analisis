import unittest
from datetime import date
from unittest.mock import patch
import os
import numpy as np

from sofascore.international import InternationalRatings, scenarios, snapshot
from sofascore.simulation import simulate_match


def fixture():
    h, a = list(snapshot()["teams"])[:2]
    return dict(
        status_type="notstarted",
        start_timestamp=1797724800,
        home_team=dict(id=int(h)),
        away_team=dict(id=int(a)),
        tournament=dict(id=16),
    )


class NationalTests(unittest.TestCase):
    def test_neutral_venue(self):
        m = fixture()
        before = scenarios(m)
        m["home_team"], m["away_team"] = m["away_team"], m["home_team"]
        after = scenarios(m)
        self.assertAlmostEqual(sum(before["home"].values()), 1)
        self.assertAlmostEqual(before["neutral"]["home"], after["neutral"]["away"])
        self.assertAlmostEqual(before["neutral"]["draw"], after["neutral"]["draw"])

    def test_invalid_inputs(self):
        for changes in [
            dict(status_type="live"),
            dict(tournament=dict(id=851)),
            dict(home_team={}),
            dict(start_timestamp=0),
            dict(start_timestamp=2000000000),
        ]:
            self.assertIsNone(scenarios({**fixture(), **changes}))

    def test_batch(self):
        games = [("h", "a", 3, 1, True), ("h", "z", 1, 1, False)]
        x, y = InternationalRatings(), InternationalRatings()
        d = date(2026, 10, 5)
        x.finish_day(d, games)
        y.finish_day(d, reversed(games))
        np.testing.assert_allclose(x.rating("h", d), y.rating("h", d))
        with self.assertRaises(ValueError):
            x.rating("h", date(2026, 10, 4))

    def test_comparison(self):
        data = dict(
            match=fixture(),
            teams={
                s: dict(
                    name=s, matches=[dict(home=True, goals_for=1, goals_against=1)] * 8
                )
                for s in ("home", "away")
            },
        )
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            preview = simulate_match(data, 1000, 42)
        self.assertEqual(preview["national_scenarios"], scenarios(data["match"]))
        self.assertNotIn("experimental_1x2", preview)
