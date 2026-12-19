"""Tests for historical trends based on observed local matches."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sofascore import trends
from sofascore.storage import HistoryStore


class TrendTests(unittest.TestCase):
    def setUp(self):
        profile = tempfile.TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.store = HistoryStore(Path(profile.name) / "history.db")
        self.service = SimpleNamespace(storage=self.store)

    def save_match(self, match_id, *, status="finished", home_score=2, away_score=1):
        match = {
            "id": match_id, "status_type": status, "start_timestamp": 1_800_000_000 + match_id,
            "home_team": {"name": "Águilas"}, "away_team": {"name": "Cádiz"},
            "tournament": {"name": "División"}, "referee": {"name": "Lucía Pérez"},
            "home_score": home_score, "away_score": away_score,
        }
        self.store.save_match(match, f"2026-12-{match_id:02d}")
        return match

    def save_stats(self, match, score="2-1", status="finished"):
        self.store.save_analysis({
            "match": match, "window": 10, "referee": {"name": "Ana Martínez"},
            "actual": {
                "status": status, "score": score, "stats_available": True,
                "home": {"cards": 2}, "away": {"cards": 0},
                "totals": {"cards": 2, "fouls": 18},
            },
        })

    def test_team_points_use_team_specific_values_and_preserve_missing_data(self):
        recent = self.save_match(2)
        self.save_match(1)
        self.save_match(3, status="inprogress")
        self.save_stats(recent)
        self.save_stats(recent, score="1-1")
        self.save_stats(recent, status="live")
        result = trends.query(self.service, "team", " CÁDIZ ")
        self.assertEqual([point["id"] for point in result["points"]], [1, 2])
        old, current = result["points"]
        self.assertIsNone(old["cards"])
        self.assertEqual(current["cards"], 0)
        self.assertEqual((current["goals"], current["goals_against"]), (1, 2))
        self.assertEqual(current["day"], "2026-12-02")

    def test_league_and_referee_points_use_match_totals(self):
        analyzed = self.save_match(1)
        self.save_match(2)
        self.save_stats(analyzed)
        self.assertEqual(trends.query(self.service, "league", "")["names"], ["División"])
        self.assertEqual(trends.query(self.service, "league", "división")["points"][0]["goals"], 3)
        self.assertEqual(trends.query(self.service, "referee", "")["names"], ["Ana Martínez", "Lucía Pérez"])
        points = trends.query(self.service, "referee", "ana martínez")["points"]
        self.assertEqual([(point["id"], point["fouls"]) for point in points], [(1, 18)])
        points = trends.query(self.service, "referee", "lucía pérez")["points"]
        self.assertEqual([(point["id"], point["fouls"]) for point in points], [(2, None)])

    def test_invalid_kind_and_empty_history(self):
        with self.assertRaises(ValueError):
            trends.query(self.service, "other", "")
        self.assertEqual(trends.query(self.service, "team", "Cádiz")["points"], [])
        self.assertEqual(trends.query(SimpleNamespace(storage=None), "team", None)["names"], [])
