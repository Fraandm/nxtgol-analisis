import unittest
from copy import deepcopy
import numpy as np
from sofascore import keeper, volume
from training.train_keeper import replay


def match(i):
    day = "2025-02-%02d" % i
    r = dict(
        id=i,
        date=day,
        timestamp=i,
        tournament_id=17,
        season_id=42,
        home_team="A",
        away_team="B",
        home_team_id=1,
        away_team_id=2,
        home_score=1,
        away_score=1,
    )
    for s in volume.SIDES:
        r[s] = dict(zip(volume.FIELDS, [12, 4, 10, 4, 1, 1, 12, 4, 10, 4, 1, 1]))
        r[s].update(date=day, saves=2, saves_against=2, home=s == "home")
    return r


class KeeperTests(unittest.TestCase):
    def test_target_not_in_features(self):
        rows = [match(i) for i in range(1, 7)]
        before = list(replay(rows))
        self.assertEqual(len(before), 1)
        rows[-1]["home"]["saves"] = 9
        rows[-1]["home"]["shots"] = 30
        rows[-1]["home_score"] = 5
        after = list(replay(rows))
        np.testing.assert_equal(before[0][3], after[0][3])
        self.assertNotEqual(before[0][4][0, 0], after[0][4][0, 0])

    def test_missing_values(self):
        data = next(replay([match(i) for i in range(1, 7)]))[2]
        for v in (None, -1, np.nan):
            data["teams"]["home"]["matches"][0]["saves"] = v
            self.assertIsNone(keeper.design(data))

    def test_saves_are_observed(self):
        data = next(replay([match(i) for i in range(1, 7)]))[2]
        a = keeper.design(data)
        data["teams"]["away"]["matches"][0]["saves"] = 0
        self.assertFalse(np.array_equal(keeper.design(data), a))
        p = keeper.forecast(data)
        self.assertAlmostEqual(
            p["home"]["mean"] + p["away"]["mean"], p["total"]["mean"]
        )
        for s in p.values():
            high, mid, low = s["over"].values()
            self.assertTrue(1 >= high >= mid >= low >= 0)

    def test_optional_projection(self):
        from unittest.mock import patch
        from sofascore import simulation
        import os

        data = next(replay([match(i) for i in range(1, 7)]))[2]
        data["match"].update(status_type="notstarted", start_timestamp=1797724800)
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            a = simulation.simulate_match(data, 1000, 17)
            b = simulation.simulate_match(data, 2000, 42)
            self.assertEqual(a["experimental_saves"], b["experimental_saves"])
            data["match"]["status_type"] = "live"
            self.assertNotIn(
                "experimental_saves", simulation.simulate_match(data, 1000, 17)
            )
            data["match"].update(status_type="notstarted", start_timestamp=1700000000)
            self.assertNotIn(
                "experimental_saves", simulation.simulate_match(data, 1000, 17)
            )
        data["match"]["start_timestamp"] = 1797724800
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
            self.assertNotIn(
                "experimental_saves", simulation.simulate_match(data, 1000, 17)
            )
