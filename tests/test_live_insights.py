import unittest
from unittest.mock import Mock, patch

from sofascore.live_insights import project, snapshot
from tests.test_apps import match_payload


def point(minute, attack, reds=(0, 0)):
    return dict(minute=minute, score=[0, 0], attack=attack, reds=reds,
                totals={"shots": sum(attack), "corners": 0, "fouls": None})


class LiveInsightsTests(unittest.TestCase):
    def test_pressure_shift_and_red_card(self):
        start = project(point(20, [4, 4]), [], {})
        next_point = project(point(30, [12, 4]), [start], {})
        self.assertEqual(next_point["pressure"], [8, 0])
        self.assertGreater(next_point["p"][0], start["p"][0])
        self.assertAlmostEqual(sum(next_point["p"]), 1)
        self.assertGreater(next_point["projected"]["shots"], 16)
        self.assertNotIn("fouls", next_point["projected"])
        red = project(point(30, [12, 4], (1, 0)), [start], {})
        self.assertLess(red["p"][0], next_point["p"][0])
        self.assertEqual(project(point(90, [12, 4]), [start], {})["p"], [0, 1, 0])

    def test_cache_minutes_and_no_statistics(self):
        service = Mock(storage=None)
        service.extractor.get_match.return_value = {"match": match_payload(status="live")}
        service.extractor.client.get_json.return_value = None
        with patch("sofascore.live_insights.time.monotonic", side_effect=[0, 4, 25, 26, 50, 51]), \
             patch("sofascore.form.match_minute", side_effect=[25, 25, 26]):
            first = snapshot(service, 9)
            self.assertIs(first, snapshot(service, 9))
            self.assertEqual(len(snapshot(service, 9)["points"]), 1)
            points = snapshot(service, 9)["points"]
            self.assertEqual(len(points), 2)
            self.assertIsNone(points[-1]["pressure"])
            self.assertEqual(points[-1]["projected"], {})
        self.assertEqual(service.extractor.get_match.call_count, 3)

    def test_recent_window_does_not_bridge_gaps(self):
        start = project(point(20, [4, 4]), [], {})
        end = project(point(40, [6, 5]), [start], {"p": [.65, .2, .15], "goals": 3})
        self.assertIsNone(end["pressure"])
        self.assertGreater(end["p"][0], end["p"][2])

    def test_early_counts_without_forecast_are_regularized(self):
        early = point(4, [1, 1])
        early["totals"]["fouls"] = 4
        self.assertAlmostEqual(project(early, [], {})["projected"]["fouls"], 33.85, delta=.02)
        self.assertEqual(project(early, [], {"totals":{"fouls": 12}})["projected"]["fouls"], 24.24)
        early["minute"] = 90
        self.assertEqual(project(early, [], {})["projected"]["fouls"], 4)
