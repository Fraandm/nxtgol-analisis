import json
import sqlite3
import unittest
from unittest.mock import Mock, patch

from sofascore import ensemble
from training import prematch_context as context, prospective


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        artifact = Mock()
        self.model = json.loads(ensemble.MODEL.read_bytes())
        # The protocol only accepts adaptive models. Use the shipped model for replay.
        artifact.read_bytes.return_value = b'{"adaptive":{"a":1},"calibrator":{"b":1}}'
        prospective.initialize(self.db, artifact)
        self.kickoff = 1800000000
        self.db.execute("INSERT INTO fixtures VALUES(1,?,?,?)", (self.kickoff, "17", self.kickoff-9000))
        self.source = Mock()
        rows = [dict(date="2027-01-0"+str(i), home=False, goals_for=1, goals_against=0,
                     opponent="Other") for i in range(1, 5)]
        self.analysis = dict(
            match=dict(id=1, start_timestamp=self.kickoff, status_type="notstarted",
                       tournament=dict(id=17), home_team=dict(name="A"), away_team=dict(name="B")),
            teams={side: dict(matches=rows) for side in ensemble.SIDES},
        )
        self.source.analysis.return_value = self.analysis
        baseline = Mock()
        baseline.simulate_match.return_value = dict(probabilities=dict(winner=dict(home=.5, draw=.3, away=.2)))
        with patch("training.prospective.time.time", return_value=self.kickoff-8000):
            self.assertTrue(prospective.record(self.db, self.source, baseline, self.model, 1, self.kickoff))
        self.original = self.db.execute("SELECT * FROM predictions").fetchone()
        self.source.analysis.reset_mock()

    def run_at(self, minutes):
        with patch("training.prematch_context.time.time", return_value=self.kickoff-60*minutes):
            context.late_cycle(self.db, self.source, self.model, 10)

    def test_initial_vector_is_replayable_and_late_context_cannot_replace_it(self):
        payload, = self.db.execute("SELECT payload FROM prematch_context").fetchone()
        self.assertEqual(len(json.loads(payload)["x"]), 25)
        with self.assertRaises(ValueError):
            context.describe(self.analysis, self.model, "[1,0,0]")
        self.source.confirmed.return_value = False
        self.run_at(60)
        self.source.analysis.assert_not_called()
        self.run_at(25)
        self.run_at(15)
        self.source.analysis.assert_called_once_with(1)
        self.assertEqual(self.db.execute("SELECT * FROM predictions").fetchone(), self.original)
        self.assertEqual(self.db.execute("SELECT payload FROM prematch_context WHERE phase='initial'").fetchone(), (payload,))
        self.assertEqual(prospective.report(self.db)["context"]["late"]["saved"], 1)

    def test_excludes_kickoff_and_changed_matches(self):
        self.run_at(90)
        self.run_at(0)
        self.source.analysis.assert_not_called()
        self.analysis["match"]["status_type"] = "inprogress"
        self.run_at(10)
        self.assertFalse(context.save(self.db, 1, "late", self.kickoff, {}))
        self.assertNotIn("late", prospective.report(self.db)["context"])
