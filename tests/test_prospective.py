import json
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from training import prospective
from training.train_ensemble import promote_pending


class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.kickoff = int(datetime.fromisoformat(prospective.START)
                           .replace(tzinfo=timezone.utc).timestamp()) + 3600
        self.now = self.kickoff - 600
        self.model = {"adaptive": {"coefficients": [1]}, "calibrator": {"version": 1}}
        self.artifact = Mock()
        self.artifact.read_bytes.return_value = json.dumps(self.model).encode()
        self.assertEqual(prospective.initialize(self.db, self.artifact), self.model)
        self.source = Mock()
        self.baseline = Mock()
        self.winner = {"home": .6, "draw": .2, "away": .2}
        self.baseline.simulate_match.return_value = {"probabilities": {"winner": self.winner}}
        self.source.analysis.return_value = {
            "match": {"id": 1, "status_type": "notstarted", "start_timestamp": self.kickoff}
        }

    def fixture(self, event=1, kickoff=None, status="notstarted"):
        return {"id": event, "kickoff": self.kickoff if kickoff is None else kickoff,
                "status": status, "league": "17"}

    def record(self, now, models=6):
        with patch.object(prospective.time, "time", return_value=now), \
                patch.object(prospective.ensemble, "forecast",
                             return_value={"models": models, "winner": self.winner}):
            return prospective.record(self.db, self.source, self.baseline,
                                      self.model, 1, self.kickoff)

    def test_league_diagnostics_keep_uncovered_and_distinguish_draws(self):
        base, model = "[0.3,0.2,0.5]", "[0.2,0.6,0.2]"
        rows = [(1, 0, base, model, 2, 2), (2, 0, base, model, 1, 2),
                (3, 0, base, None, 0, 0), (4, 0, None, None, 1, 0)]
        report = prospective.cohort_diagnostics(rows, {1:"a",2:"a",3:"a",4:"b"})
        self.assertEqual(report["a"]["coverage"], 2/3)
        self.assertEqual(report["a"]["actual"], [0,1,1])
        self.assertEqual(report["a"]["reference"]["correct"], [0,0,1])
        self.assertEqual(report["a"]["experimental"]["predictions"], [0,2,0])
        self.assertEqual(report["b"]["missing_base"], 1)
        self.assertNotIn("experimental", report["b"])

    def test_context_trial_uses_one_timestamp_for_all_three_arms(self):
        from training import context_scoring, prematch_context
        self.model["context_trial"] = {}
        prospective.register(self.db, [self.fixture()], self.now)
        initial = dict(control=[.6,.2,.2], candidate=[.5,.3,.2])
        late = dict(control=[.1,.2,.7], candidate=[.2,.2,.6])
        def select():
            rows, controls = context_scoring.select(self.db, prospective.eligible_rows(self.db))
            return (json.loads(rows[0][2]), json.loads(rows[0][3]), controls[1])
        def snapshot(*args):
            return {"schema": 1, "x": [1.]}
        with patch.object(prematch_context, "describe", side_effect=snapshot), \
                patch.object(context_scoring, "score", side_effect=[initial,late]):
            self.assertTrue(self.record(self.now+1))
            self.assertEqual(select(), ([.6,.2,.2], [.5,.3,.2], ("initial",[.6,.2,.2])))
            self.winner.update(home=.2, draw=.4, away=.4)
            with patch.object(prospective.time, "time", return_value=self.kickoff-350), \
                    patch.object(prospective.ensemble, "forecast", return_value={"models": 6}):
                for _ in range(2):
                    prematch_context.late_cycle(self.db, self.source, self.model, 10, baseline=self.baseline)
            self.assertEqual(select(), ([.2,.4,.4], [.2,.2,.6], ("late",[.1,.2,.7])))
            self.assertEqual(self.baseline.simulate_match.call_count, 2)
        with self.db:
            self.db.execute("UPDATE prematch_context SET observed=? WHERE phase='late'", (self.kickoff,))
        self.assertEqual(select(), ([.6,.2,.2], [.5,.3,.2], ("initial",[.6,.2,.2])))

    def test_reservation_and_prediction_are_frozen(self):
        prospective.register(self.db, [self.fixture(), self.fixture(2, self.now),
                                       self.fixture(3, status="inprogress")], self.now)
        self.assertTrue(self.record(self.now + 1))
        original = self.db.execute("SELECT * FROM predictions").fetchone()
        self.winner.update(home=.2, away=.6)
        prospective.register(self.db, [self.fixture()], self.now + 2)
        self.assertFalse(self.record(self.now + 2))
        self.assertEqual(self.db.execute("SELECT id, registered FROM fixtures").fetchall(),
                         [(1, self.now)])
        self.assertEqual(self.db.execute("SELECT * FROM predictions").fetchall(), [original])
        self.artifact.read_bytes.return_value = json.dumps(dict(self.model, revision=2)).encode()
        with self.assertRaises(ValueError):
            prospective.initialize(self.db, self.artifact)
        self.assertEqual(prospective.initialize(self.db), self.model)

    def test_reprogrammed_and_late_matches_are_excluded(self):
        prospective.register(self.db, [self.fixture()], self.now)
        new_kickoff = self.kickoff + 900
        prospective.register(self.db, [self.fixture(kickoff=new_kickoff)], self.now + 1)
        self.source.analysis.return_value["match"]["start_timestamp"] = new_kickoff
        self.assertFalse(self.record(self.now + 1))
        self.baseline.simulate_match.assert_not_called()
        self.source.analysis.return_value["match"]["start_timestamp"] = self.kickoff
        self.assertFalse(self.record(self.kickoff))
        self.source.result.return_value = (new_kickoff, (2, 1))
        prospective.verify(self.db, self.source, new_kickoff + 7200)
        self.assertEqual(self.db.execute("SELECT kickoff FROM fixtures").fetchall(),
                         [(self.kickoff,)])
        self.assertEqual(self.db.execute("SELECT * FROM results").fetchall(), [])
        self.assertEqual(prospective.report(self.db)["exclusions"], {"rescheduled": 1})

    def test_voided_fixture_preserves_frozen_prediction_and_missing_result_is_retried(self):
        prospective.register(self.db, [self.fixture(), self.fixture(2)], self.now)
        self.assertTrue(self.record(self.now + 1))
        self.source.result.side_effect = [prospective.FixtureVoided("cancelled"), None,
                                          (self.kickoff, [2, 0])]
        prospective.verify(self.db, self.source, self.kickoff + 8000)
        prospective.verify(self.db, self.source, self.kickoff + 9000)
        self.assertEqual(self.source.result.call_count, 3)
        self.assertEqual(self.db.execute("SELECT id FROM predictions").fetchall(), [(1,)])
        self.assertEqual(self.db.execute("SELECT id FROM results").fetchall(), [(2,)])
        result = prospective.report(self.db)
        self.assertEqual(result["registered"], 2)
        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["exclusions"], {"cancelled": 1})
        self.assertEqual(result["paired"], 0)

    def test_500_in_one_day_do_not_freeze_the_cohort(self):
        prospective.register(self.db, [self.fixture(i) for i in range(500)], self.now)
        with self.db:
            self.db.execute("""INSERT INTO predictions
                SELECT id,registered,'[0,0,1]','[0,0,1]','s' FROM fixtures""")
            self.db.execute("INSERT INTO results SELECT id,0,1 FROM fixtures")
        result = prospective.report(self.db)
        self.assertEqual((result["paired"], result["days"], result["leagues"]), (500, 1, 1))
        self.assertNotIn("cohort", result)
        self.assertNotIn("experimental", result)

    def test_incomplete_schedule_is_visible_until_successful_retry(self):
        day = prospective.START
        prospective.register(self.db, [self.fixture()], self.now, day=day, failures=[17])
        self.assertEqual(prospective.report(self.db)["incomplete_schedule_days"], [day])
        prospective.register(self.db, [self.fixture()], self.now+1, day=day)
        self.assertEqual(prospective.report(self.db)["incomplete_schedule_days"], [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM schedules").fetchone()[0], 2)

    def test_unavailable_candidate_keeps_baseline_without_a_pair(self):
        prospective.register(self.db, [self.fixture()], self.now)
        self.assertTrue(self.record(self.now + 1, models=0))
        self.source.result.return_value = (self.kickoff, (2, 1))
        prospective.verify(self.db, self.source, self.kickoff + 7200)
        report = prospective.report(self.db)
        self.assertEqual((report["baseline"], report["candidate"], report["paired"]), (1, 0, 0))
        self.assertEqual(report["verified"], 1)

    def test_shadow_protocol_cannot_replace_the_incumbent(self):
        with tempfile.TemporaryDirectory() as folder:
            candidate = Path(folder)/"shadow.json"
            candidate.write_text(json.dumps(dict(self.model, context_trial={})))
            database = candidate.with_suffix(".db")
            db = sqlite3.connect(database)
            try:
                prospective.initialize(db, candidate)
            finally:
                db.close()
            with patch.object(prospective, "report", return_value={"passed": True}):
                self.assertFalse(prospective.approved(candidate, database))

    @patch("training.prospective.time.time", return_value=1900000000)
    def test_promotion_requires_matching_incumbent_and_exact_forward_evidence(self, clock):
        with tempfile.TemporaryDirectory() as folder:
            active = Path(folder)/"ensemble.json"
            pending = active.with_suffix(".pending.json")
            audit = active.with_suffix(".validation.json")
            active.write_bytes(b'{"old":true}')
            pending.write_bytes(self.artifact.read_bytes())
            audit.write_text(json.dumps(dict(
                passed=True, promoted=False,
                candidate_sha256=hashlib.sha256(pending.read_bytes()).hexdigest(),
                incumbent_sha256=hashlib.sha256(active.read_bytes()).hexdigest())))
            self.assertFalse(promote_pending(active, audit, pending))
            db = sqlite3.connect(pending.with_suffix(".db"))
            try:
                prospective.initialize(db, pending)
                self.assertFalse(promote_pending(active, audit, pending))
                prospective.register(db, [
                    dict(self.fixture(i, self.kickoff+(i//50)*86400), league=str(i % 4))
                    for i in range(500)], self.now)
                with db:
                    db.executemany("INSERT INTO predictions VALUES(?,?,?,?,?)",
                        [(i, self.now+1, "[0.5,0.3,0.2]", "[0.1,0.1,0.8]", "s") for i in range(500)])
                    db.executemany("INSERT INTO results VALUES(?,?,?)", [(i, 1, 2) for i in range(500)])
            finally:
                db.close()
            active.write_bytes(b'{"different":true}')
            self.assertFalse(promote_pending(active, audit, pending))
            active.write_bytes(b'{"old":true}')
            cutoff = (self.kickoff // 86400 + 10) * 86400
            clock.return_value = cutoff - 1
            self.assertFalse(promote_pending(active, audit, pending))
            self.assertTrue(pending.exists())
            clock.return_value = cutoff
            self.assertTrue(promote_pending(active, audit, pending))
            self.assertEqual(active.read_bytes(), self.artifact.read_bytes())
            self.assertFalse(promote_pending(active, audit, pending))

    @patch("training.prospective.time.time", return_value=1900000000)
    def test_cohort_at_threshold_waits_for_all_same_day_results(self, clock):
        prospective.register(self.db, [
            dict(self.fixture(event, self.kickoff+min(9, event//50)*86400), league=str(event % 4))
            for event in range(1, 502)], self.now)
        probabilities = json.dumps([.6, .2, .2])
        with self.db:
            self.db.executemany("INSERT INTO predictions VALUES(?,?,?,?,?)", [
                (event, self.now + 1, probabilities, probabilities if event <= 500 else None, "snapshot")
                for event in range(1, 502)
            ])
            self.db.executemany("INSERT INTO results VALUES(?,?,?)",
                                [(event, 2, 1) for event in range(1, 500)])
        report = prospective.report(self.db)
        self.assertEqual(report["paired"], 499)
        self.assertFalse(report["passed"])
        self.assertNotIn("cohort", report)
        with self.db:
            self.db.execute("INSERT INTO results VALUES(500,1,1)")
        report = prospective.report(self.db)
        self.assertEqual(report["paired"], 500)
        self.assertTrue(report["waiting_results"])
        cutoff = (self.kickoff // 86400 + 10) * 86400
        clock.return_value = cutoff - 7200
        prospective.register(self.db, [self.fixture(502, cutoff-3600),
                                       self.fixture(503, cutoff+3600)], clock.return_value)
        self.source.schedule.return_value = []
        self.source.failed_tournaments = []
        self.source.result.return_value = None
        with patch.object(prospective, "reference"), patch.object(prospective, "record") as record:
            prospective.cycle(self.db, self.source, {"until": 0}, 10)
        self.source.schedule.assert_called_once()
        self.assertEqual([call.args[4] for call in record.call_args_list], [502])
        with self.db:
            self.db.execute("INSERT INTO voided VALUES(502,?, 'cancelled', NULL)", (clock.return_value,))
            self.db.execute("INSERT INTO results VALUES(501,0,1)")
        clock.return_value = cutoff - 1
        waiting = prospective.report(self.db)
        self.assertTrue(waiting["waiting_day_end"])
        self.assertFalse(waiting["passed"])
        self.assertNotIn("experimental", waiting)
        self.assertNotIn("by_league", waiting)
        self.assertNotIn("cohort", waiting)
        clock.return_value = cutoff
        report = prospective.report(self.db)
        self.assertEqual(report["cohort"], 501)
        self.assertEqual(report["accuracy_delta_ci95"], [0., 0.])
        self.assertAlmostEqual(report["coverage"], 500 / 501)
        self.assertFalse(report["passed"])
