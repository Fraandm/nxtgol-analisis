import unittest
from datetime import datetime, timezone
from training.schedule_context import describe


class ScheduleContextTests(unittest.TestCase):
    def test_excludes_same_day_and_future_and_private_fields(self):
        kickoff = datetime(2026, 12, 20, 18, tzinfo=timezone.utc).timestamp()
        analysis = {"source": "test", "match": {"start_timestamp": kickoff, "round": 5, "id": 9},
                    "teams": {"home": {"matches": [
                        {"start_time": "2026-12-20T01:00:00Z", "home": False, "opponent": "secret"},
                        {"start_time": "2026-12-21T01:00:00Z", "home": False},
                        {"start_time": "2026-12-18T18:00:00Z", "home": False},
                    ]}}, "standings": {"home": {"position": 2, "team": "secret"}}}
        result = describe(analysis)
        self.assertEqual(result["teams"]["home"]["rest_hours"], 48)
        self.assertEqual(result["teams"]["home"]["matches_previous_14_days"], 1)
        self.assertEqual(result["teams"]["home"]["away_previous_14_days"], 1)
        self.assertEqual(result["teams"]["home"]["standings"], {"position": 2})
        self.assertNotIn("secret", str(result))

    def test_missing_data_not_invented(self):
        result = describe({})
        self.assertIsNone(result["teams"]["home"]["rest_hours"])
        self.assertIsNone(result["teams"]["home"]["matches_previous_14_days"])
        self.assertIn("kickoff", result["missing"])

    def test_unknown_venue_and_timestamp_reported(self):
        result = describe({"match": {"start_timestamp": 1797796800}, "teams": {"home": {"matches": [
            {"start_time": "2026-12-18T12:00:00Z"}, {"date": "2026-12-17"}]}}})
        self.assertIsNone(result["teams"]["home"]["away_previous_14_days"])
        self.assertIn("home.history_timestamps", result["missing"])
        self.assertIn("home.home_away", result["missing"])
