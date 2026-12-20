import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from sofascore import maintenance, validation_status, workspace
from sofascore.storage import HistoryStore
from training import prospective


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.store = HistoryStore(self.path / "history.db")

    def test_backup_reversible_preserves_layout_and_session(self):
        store = self.store
        store.save_analysis({"match":{"id":1}})
        backup = workspace.backup(store)
        store.save_analysis({"match":{"id":2}})
        prefs = workspace.layout(store, {"home":True})
        session = dict(view="radar", day="2026-12-20", match=2)
        maintenance.session(store, session)
        with self.assertRaises(ValueError):
            maintenance.restore(store, {"name":backup.name})
        with self.assertRaises(ValueError):
            maintenance.restore(store, {"name":"../history.db", "confirmation":"RESTAURAR"})
        response = maintenance.restore(store, {"name":backup.name, "confirmation":"RESTAURAR"})
        self.assertEqual(maintenance.inspect_store(store)["analyses"], 1)
        self.assertEqual(maintenance.session(store), session)
        self.assertEqual(workspace.layout(store), prefs)
        maintenance.restore(store, {"name":response["backup"], "confirmation":"RESTAURAR"})
        self.assertEqual(maintenance.inspect_store(store)["analyses"], 2)

    def test_radar_retains_previous_distinct_simulation(self):
        for stamp, prob in [(1,.60),(2,.69),(2,.69)]:
            workspace.save_card(self.store, 44, {"timestamp":stamp,"winner":{"home":prob}})
        result = workspace.cards(self.store, list(range(1,1101)))[44]
        self.assertEqual(result["previous"], {"winner":{"home":.60},"timestamp":1})

    @patch("sofascore.validation_status.scheduled_tasks", return_value=[])
    def test_read_only_status_hides_outcomes(self, _):
        path = self.path/"cohort.db"
        self.assertFalse(validation_status.status(path)["available"])
        self.assertFalse(path.exists())
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        prospective.initialize(db, b'{"version":"test","adaptive":{"a":1},"calibrator":{"a":1}}')
        with db:
            db.execute("INSERT INTO fixtures VALUES(1,2000000000,'17',100)")
            db.execute("INSERT INTO predictions VALUES(1,150,'base','candidate','s')")
            db.execute("INSERT INTO results VALUES(1,2,1)")
        before = path.read_bytes()
        status = validation_status.status(path)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(status["paired"], 1)
        self.assertTrue(status["integrity"])
        for key in ("accuracy", "brier", "winner", "log_loss", "score", "predictions"):
            self.assertNotIn(key, json.dumps(status))
        validation_status.project(db)
        with self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM results")
