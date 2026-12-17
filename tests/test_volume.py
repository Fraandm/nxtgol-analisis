import os
import unittest
from unittest.mock import patch
import numpy as np
from sofascore import volume, simulation


def example():
    data = dict(
        teams={},
        standings={},
        match=dict(
            status_type="notstarted",
            start_timestamp=1797724800,
            tournament=dict(id=999999),
        ),
    )
    for s in volume.SIDES:
        rows = []
        for i in range(10):
            row = dict(zip(volume.FIELDS, [13, 5, 11, 6, 2, 1, 10, 3, 14, 4, 1, 0]))
            rows.append(dict(row, home=bool(i % 2), stats_available=True))
        data["teams"][s] = dict(name=s, matches=rows)
        data["standings"][s] = dict(
            matches=10, points_per_game=1.5, goal_difference_per_game=0.2
        )
    return data


class VolumeTests(unittest.TestCase):
    def test_bounds(self):
        out = volume.forecast(example())
        for key in volume.KEYS:
            self.assertAlmostEqual(
                out["total"][key], out["home"][key] + out["away"][key]
            )
            p = list(out["over"][key].values())
            self.assertTrue(1 >= p[0] >= p[1] >= p[2] >= 0)
        self.assertGreaterEqual(out["total"]["shots"], out["total"]["shots_on_target"])

    def test_history(self):
        data = example()
        for r in data["teams"]["home"]["matches"][:6]:
            r["shots"] = np.nan
        self.assertIsNone(volume.forecast(data))

    def test_deterministic(self):
        data = example()
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            a = simulation.simulate_match(data, 1000, 42)
            b = simulation.simulate_match(data, 2000, 7)
            self.assertEqual(a["experimental_volume"], b["experimental_volume"])
            data["match"]["status_type"] = "finished"
            self.assertNotIn(
                "experimental_volume", simulation.simulate_match(data, 1000, 42)
            )
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
            data["match"]["status_type"] = "notstarted"
            self.assertNotIn(
                "experimental_volume", simulation.simulate_match(data, 1000, 42)
            )


class DisciplineTests(unittest.TestCase):
    def test_referee_scope_and_sample(self):
        from sofascore.simulation_cache import fingerprint

        d = example()
        base = volume.forecast(d)
        d["referee"] = {
            "sample": dict(matches=6, cards_per_match=4, fouls_per_match=32)
        }
        self.assertEqual(volume.forecast(d), base)
        d["match"]["tournament"].update(category="England", name="League One")
        key = fingerprint(d, 1000, 42)
        result = volume.forecast(d)
        self.assertEqual(result["referee_matches"], 6)
        total = result["total"]["fouls"]
        self.assertAlmostEqual(total, result["home"]["fouls"] + result["away"]["fouls"])
        self.assertGreater(total, base["total"]["fouls"])
        self.assertEqual(result["over"]["cards"], base["over"]["cards"])
        d["referee"]["sample"]["matches"] = 1
        self.assertNotEqual(key, fingerprint(d, 1000, 42))
        self.assertEqual(volume.forecast(d), base)

    def test_no_fallback_to_career(self):
        d = example()
        d["match"]["tournament"]["id"] = 17
        for sample in (
            {},
            {"matches": 4, "fouls_per_match": float("nan"), "cards_per_match": 3},
        ):
            d["referee"] = dict(fouls_per_match=29, sample=sample)
            self.assertNotIn("referee_matches", volume.forecast(d))

    def test_referee_reliability(self):
        from sofascore.discipline import design, totals, parameters

        x = volume.design(example())

        def estimate(n):
            z = design(
                x, dict(sample=dict(matches=n, cards_per_match=3, fouls_per_match=35))
            )
            return totals(z, parameters())[0]

        self.assertLess(estimate(1), estimate(2))
        self.assertLess(estimate(2), estimate(6))


class LocalTotalTests(unittest.TestCase):
    def test_no_table_or_cards(self):
        d = example()
        d.pop("standings")
        for team in d["teams"].values():
            for r in team["matches"]:
                del r["cards"], r["cards_against"]
        out = volume.forecast(d)
        self.assertTrue(out["totals_only"])
        self.assertNotIn("home", out)
        self.assertEqual(list(out["total"]), list(volume.KEYS[:4]))
        for k, lines in out["over"].items():
            self.assertEqual(
                list(lines), list(map(str, simulation.OVER_UNDER_LINES[k]))
            )
            a, b, c = lines.values()
            self.assertTrue(1 >= a >= b >= c >= 0)
        for r in d["teams"]["away"]["matches"][:6]:
            r.pop("home")
        self.assertIsNone(volume.forecast(d))
