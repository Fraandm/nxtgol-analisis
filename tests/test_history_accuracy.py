"""Historial de pronósticos sin acceso al diario del usuario."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sofascore.webapp import WebService

from sofascore.storage import HistoryStore
from tests.test_apps import analysis_payload, match_payload, summary_payload


class AccuracyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = HistoryStore(Path(folder.name) / "test.db")

    def save_before(self, now=100):
        analysis = analysis_payload()
        analysis["match"] = match_payload(status="notstarted", home_score=None, away_score=None)
        analysis["match"]["start_timestamp"] = 200
        analysis["actual"] = {}
        with patch("sofascore.storage.time.time", return_value=now):
            self.store.save_prediction(summary_payload(), analysis)

    def test_preserve_prematch_after_replay(self):
        self.save_before()
        self.store.update_match_result(match_payload())
        summary = summary_payload()
        summary["probabilities"]["winner"] = dict(home=0.1, draw=0.2, away=0.7)
        self.store.save_prediction(summary, analysis_payload())
        metrics = self.store.accuracy()
        self.assertEqual(metrics["correct"], 0)
        self.assertEqual(metrics["prematch"]["correct"], 1)
        self.assertAlmostEqual(metrics["prematch"]["brier"], .39**2 + .22**2 + .17**2)
        self.store.clear()
        self.store.save_prediction(summary, analysis_payload())
        self.assertEqual(self.store.accuracy()["prematch"]["total"], 0)

    def test_discard_late_and_duplicate(self):
        self.save_before(200)
        self.store.update_match_result(match_payload())
        summary = summary_payload()
        summary["meta"]["seed"] = 51
        self.store.save_prediction(summary, analysis_payload())
        metrics = self.store.accuracy()
        self.assertEqual(metrics["total"], 1)
        self.assertEqual(metrics["prematch"]["total"], 0)

    def test_refresh_only_after_kickoff_and_retry_after_failure(self):
        self.save_before()
        service = Mock(storage=self.store)
        service.extractor.get_match.side_effect = [OSError(), {"match": match_payload()}]
        with patch("sofascore.storage.time.time", return_value=150):
            self.assertEqual(WebService.refresh_results(service)["checked"], 0)
        with patch("sofascore.storage.time.time", return_value=300):
            self.assertEqual(WebService.refresh_results(service)["failed"], 1)
            self.assertEqual(WebService.refresh_results(service)["checked"], 0)
        with patch("sofascore.storage.time.time", return_value=400):
            self.assertEqual(WebService.refresh_results(service)["finished"], 1)
        self.assertEqual(self.store.accuracy()["prematch"]["total"], 1)
        self.assertEqual(self.store.pending_results(), [])

    def test_invalid_probabilities(self):
        summary = summary_payload()
        summary["probabilities"]["winner"] = dict(home=1.1, draw=-0.1, away=0)
        self.store.save_prediction(summary, analysis_payload())
        self.assertEqual(self.store.accuracy()["total"], 0)
