"""Fixture-level version comparisons before kickoff, without user data."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sofascore.storage import HistoryStore
from tests.test_apps import analysis_payload, match_payload, summary_payload


class VersionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = HistoryStore(Path(folder.name) / "version.db")

    def save(self, now, base, candidate=None, offline=False, models=5):
        data = analysis_payload()
        data.update(match=dict(match_payload(status="notstarted", home_score=None, away_score=None),
                               start_timestamp=200), actual={}, offline=offline)
        s = summary_payload()
        s["meta"]["model_version"] = base
        if candidate:
            s["ensemble"] = dict(version=candidate, models=models, winner=dict(home=.3, draw=.2, away=.5))
        with patch("sofascore.storage.time.time", return_value=now):
            self.store.save_prediction(s, data)

    def test_paired_baselines_survive_changes_and_replays(self):
        self.save(100, "1", "a")
        self.save(130, "2", "b")
        self.save(170, "3")
        self.save(120, "2", "b")
        self.save(200, "4", "c")
        self.store.update_match_result(dict(match_payload(), status_code=100))
        row, = self.store.performance()["items"]
        self.assertEqual(row["score"], [2, 1])
        self.assertEqual(row["version"], "3")
        samples = {v["version"]: v for v in row["versions"]}
        self.assertEqual(set(samples), {"1", "2", "3", "a", "b"})
        self.assertEqual(samples["a"]["base_version"], "1")
        self.assertEqual(samples["a"]["base"], samples["1"]["p"])
        self.assertEqual(samples["b"]["created"], 130)
        self.assertEqual(samples["b"]["p"], [.3, .2, .5])
        self.assertEqual(samples["2"]["markets"]["goals"]["2.5"]["over"], .6)
        self.store.clear()
        self.save(150, "5")
        self.assertEqual(len(self.store.performance()["items"][0]["versions"]), 1)

    def test_only_authentic_previews(self):
        self.save(100, "1", "a", offline=True)
        self.save(201, "2", "b")
        self.assertEqual(self.store.performance()["items"], [])

    def test_missing_coverage_is_not_an_independent_forecast(self):
        self.save(100, "1", "sin cobertura", models=0)
        item, = self.store.performance()["items"]
        self.assertEqual([v["role"] for v in item["versions"]], ["base"])
