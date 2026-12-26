import math
import unittest
from copy import deepcopy

from training.context_features import features
from training.lineup_context import describe as describe_lineups
from training.schedule_context import describe as describe_schedule


def payload():
    def side(value, missing):
        return {
            "players": [
                {"position": position, "market_value": value, "substitute": False}
                for position in ["G", "D", "D", "D", "D", "M", "M", "M", "F", "F", "F"]
            ],
            "missing_players": missing,
        }

    analysis = {
        "match": {"start_timestamp": 1797796800},
        "lineups": {"confirmed": True, "home": side(20, []), "away": side(10, [])},
        "teams": {
            "home": {"matches": [{"start_time": "2026-12-18T12:00:00Z", "home": True}]},
            "away": {"matches": [{"start_time": "2026-12-17T12:00:00Z", "home": False}]},
        },
    }
    return {"schema": 1, "x": [], "lineup": describe_lineups(analysis),
            "schedule": describe_schedule(analysis)}


class ContextFeatureTests(unittest.TestCase):
    def test_fixed_order_finite_bounded_values_and_known_zero(self):
        complete = features(payload())
        empty = features({})
        self.assertTrue(complete)
        self.assertEqual(list(complete), list(empty))
        for vector in (complete, empty):
            for key, value in vector.items():
                self.assertIsInstance(key, str)
                self.assertIsInstance(value, float)
                self.assertTrue(math.isfinite(value))
                self.assertLessEqual(abs(value), 1.0)
        self.assertEqual(complete["missing_weight"], 0.0)
        self.assertEqual(complete["missing_weight_available"], 1.0)
        self.assertEqual(empty["missing_weight"], 0.0)
        self.assertEqual(empty["missing_weight_available"], 0.0)

    def test_incomplete_context_is_not_treated_as_observed_zero(self):
        data = payload()
        data["lineup"]["home"]["starters"]["valued_count"] = 10
        data["schedule"]["teams"]["home"]["rest_hours"] = None
        vector = features(data)
        self.assertEqual(vector["starters_value_available"], 0.0)
        self.assertEqual(vector["starters_value"], 0.0)
        self.assertEqual(vector["rest_hours_available"], 0.0)
        self.assertEqual(vector["rest_hours"], 0.0)
        data["lineup"]["confirmed"] = False
        self.assertEqual(features(data)["starters_value_available"], 0.0)

    def test_home_away_swap_reverses_observed_contrasts(self):
        data = payload()
        swapped = deepcopy(data)
        for block in (swapped["lineup"], swapped["schedule"]["teams"]):
            block["home"], block["away"] = block["away"], block["home"]
        original, reverse = features(data), features(swapped)
        for key in ("starters_value", "rest_hours", "away_previous_14_days"):
            self.assertEqual(original[key + "_available"], 1.0)
            self.assertNotEqual(original[key], 0.0)
            self.assertAlmostEqual(original[key], -reverse[key])
            self.assertEqual(original[key + "_available"], reverse[key + "_available"])


if __name__ == "__main__":
    unittest.main()
