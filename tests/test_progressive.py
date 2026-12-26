import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from sofascore import ensemble
from training import prospective, progressive
from training.train_ensemble import adapt


class ProgressiveTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        parent = {}
        self.x = np.ones((120, 28))
        self.x[:, 18] = np.arange(120)-60
        # Build a synthetic 28-column component without dependencies on training libraries.
        parent.update(mean=[0.]*28, std=[1.]*28, trees=[],
                      nn=[[np.zeros((28, 3)).tolist()], [[.2, 0, -.2]]],
                      bayes=[np.zeros((3,28)).tolist(), np.ones((3,28)).tolist(), [.4,.3,.3]],
                      leagues={}, ratings={}, until=1,
                      **{"global": dict(weights=[.2]*5, correction=[1.]*3)})
        days = np.arange(120)//10
        raw = ensemble.components(self.x, parent)
        probs, _ = adapt(parent, raw, self.x, np.arange(120)%3, np.resize(["0","1"],120),
                         days < 4, days >= 4, days)
        self.probs = probs.tolist()
        artifact = Mock()
        artifact.read_bytes.return_value = json.dumps(parent).encode()
        self.model = prospective.initialize(self.db, artifact)
        self.start = 1800000000
        self.now = self.start+14*86400

    def seed(self, n):
        with self.db:
            for i in range(n):
                kickoff = self.start+(i//50)*86400
                created = kickoff-3600
                self.db.execute("INSERT INTO fixtures VALUES(?,?,?,?)",
                                (i, kickoff, str(i%2), created-1))
                self.db.execute("INSERT INTO predictions VALUES(?,?,?,?,?)",
                                (i,created,"[0.5,0.25,0.25]",json.dumps(self.probs[i%120]),"hash"))
                self.db.execute("INSERT INTO results VALUES(?,?,?)", (i, i%3, 1))
                self.db.execute("INSERT INTO verified_at VALUES(?,?)", (i,kickoff+7200))
                for phase in ("initial", "late"):
                    values = self.x[i%120].tolist() if phase == "initial" else ["unusable"]
                    self.db.execute("INSERT INTO prematch_context VALUES(?,?,?,?)",
                                    (i, phase, created if phase=="initial" else kickoff-600,
                                     json.dumps(dict(schema=1, x=values))))

    def close(self):
        with patch("training.progressive.time.time", return_value=self.now):
            progressive.close(self.db)

    def test_no_artifact_before_close(self):
        self.seed(499)
        self.close()
        self.assertIsNone(self.db.execute("SELECT * FROM learning").fetchone())

    def test_third_cohort_is_disjoint_and_does_not_retrain_on_restart(self):
        from training import context_trial
        first = self.db
        second, trial = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
        self.addCleanup(second.close)
        self.addCleanup(trial.close)
        self.seed(500)
        with first:
            first.execute("DELETE FROM prematch_context WHERE phase='late'")
        self.close()
        child = progressive.successor(first, second)
        self.db = second
        self.start += 20*86400
        self.now += 20*86400
        self.probs = ensemble.combine(ensemble.components(self.x, child), self.x,
                                      np.resize(["0","1"],120), child).tolist()
        self.seed(500)
        with second:
            for table in ("fixtures", "predictions", "results", "verified_at", "prematch_context"):
                second.execute(f"UPDATE {table} SET id=id+500")
        now = self.now + 86400
        utc_day = context_trial._utc_day
        with patch("training.context_trial._utc_day", side_effect=lambda t=None: utc_day(t or now)), \
             patch("training.context_candidate.time.time", return_value=now):
            with self.assertRaisesRegex(ValueError, "abierta"):
                context_trial.freeze(first, second, trial)
            self.close()
            model = context_trial.freeze(first, second, trial)
            self.assertEqual(model["until"], utc_day(now))
            self.assertEqual(trial.execute("SELECT count(*) FROM previous_fixtures").fetchone()[0], 1000)
            with patch("training.context_candidate.develop", side_effect=AssertionError("refit")):
                self.assertEqual(context_trial.freeze(first, second, trial), model)
            with patch("training.context_trial._inference_digest", return_value="changed"):
                with self.assertRaisesRegex(ValueError, "inferencia"):
                    prospective.report(trial)
            with trial:
                trial.execute("DELETE FROM previous_fixtures WHERE id=44")
            with self.assertRaisesRegex(ValueError, "otro ensayo"):
                context_trial.freeze(first, second, trial)

    def test_context_training_never_reads_open_results(self):
        from training.context_candidate import develop
        self.seed(500)
        queries = []
        self.db.set_trace_callback(queries.append)
        with self.assertRaisesRegex(ValueError, "abierta"):
            develop(self.db)
        self.assertEqual(len(queries), 1)
        self.assertIn("FROM learning", queries[0])

    def test_context_training_uses_same_phase_and_delayed_verification_embargo(self):
        from training.context_candidate import develop
        from tests.test_context_features import payload
        self.seed(500)
        context = payload()
        context["x"] = self.x[0].tolist()
        with self.db:
            self.db.execute("UPDATE prematch_context SET payload=? WHERE phase='late'",
                            (json.dumps(context),))
            self.db.execute("UPDATE prematch_context SET observed=? WHERE phase='late' AND id=1",
                            (self.start+1,))
            self.db.execute("UPDATE verified_at SET observed=? WHERE id=2", (self.now-1,))
        self.close()
        with patch("training.context_candidate.time.time", return_value=self.now+1):
            report = develop(self.db)
            self.assertEqual(report["status"], "development_only")
            self.assertEqual(report["late"], 499)
            self.assertEqual(report["embargo"], 1)
            self.assertEqual(report["training"], 299)
            self.assertEqual(report["diagnostic"]["reference"]["n"], 200)
            self.assertEqual(report["diagnostic"]["contextual"]["n"], 200)
            json.dumps(report, allow_nan=False)
            self.db.execute("UPDATE predictions SET candidate='[0,1,0]' WHERE id=1")
            with self.assertRaisesRegex(ValueError, "reproduce"):
                develop(self.db)

    def test_closure_is_idempotent_and_excludes_late_and_future_information(self):
        self.seed(600)
        with self.db:
            self.db.execute("INSERT INTO voided VALUES(0,?,'cancelled',NULL)", (self.now-1,))
            self.db.execute("UPDATE verified_at SET observed=? WHERE id=1", (self.now+1,))
            self.db.execute("DELETE FROM prematch_context WHERE id=2 AND phase='initial'")
        self.close()
        saved = self.db.execute("SELECT manifest,artifact FROM learning").fetchone()
        audit, child = map(json.loads, saved)
        self.assertEqual(audit["excluded"], [0])
        self.assertEqual(audit["used"], list(range(3,550)))
        self.assertEqual(audit["status"], "requires_new_cohort")
        self.assertEqual(child["calibration_n"], 347)
        self.assertEqual(sum(b[1] for b in child["confidence"].values()), 200)
        self.assertEqual(child["adaptive"], self.model["adaptive"])
        control = prospective.calibration_control(child, {"x": self.x[0].tolist()}, "0")
        np.testing.assert_allclose(control["probabilities"], self.probs[0])
        self.assertEqual(control["parent"], audit["parent"])
        self.assertEqual(child["until"], ensemble.day(self.now))
        next_db = sqlite3.connect(":memory:")
        self.addCleanup(next_db.close)
        self.assertEqual(progressive.successor(self.db, next_db), child)
        # Includes a voided event, a scored event and one beyond the parent's cutoff.
        prospective.register(next_db, [
            dict(id=i, kickoff=self.now+86400, league="7", status="notstarted")
            for i in (0, 3, 590, 999)], self.now)
        self.assertEqual(next_db.execute("SELECT id FROM fixtures").fetchall(), [(999,)])
        self.assertEqual(prospective.report(next_db)["paired"], 0)
        self.close()
        self.assertEqual(self.db.execute("SELECT manifest,artifact FROM learning").fetchone(), saved)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"child.json"
            progressive.export(self.db, path)
            self.assertEqual(json.loads(path.read_bytes()), child)
            with self.assertRaises(FileExistsError):
                progressive.export(self.db, path)

    def test_changed_input_fails_closed(self):
        self.seed(500)
        with self.db:
            self.db.execute("UPDATE predictions SET candidate='[1,0,0]' WHERE id=3")
        with self.assertRaisesRegex(ValueError, "reproducen"):
            self.close()
        self.assertIsNone(self.db.execute("SELECT * FROM learning").fetchone())

    @patch("training.prospective.time.time", return_value=1900000000)
    def test_calibration_control_needs_all_simultaneous_pairs(self, clock):
        self.seed(500)
        self.model["calibration_control"] = {"parent":"original"}
        encoded = json.dumps({"control":{"parent":"original","probabilities":[.5,.25,.25]}})
        with self.db:
            self.db.execute("UPDATE protocol SET model=?", (json.dumps(self.model),))
            self.db.execute("UPDATE prematch_context SET payload=?", (encoded,))
            self.db.execute("UPDATE prematch_context SET observed=observed+1 WHERE id=1 AND phase='initial'")
        status = prospective.report(self.db)
        self.assertFalse(status["passed"])
        self.assertEqual(status["recalibration"], {"complete":False,"n":499,"passed":False})
        with self.db:
            self.db.execute("UPDATE prematch_context SET observed=observed-1 WHERE id=1 AND phase='initial'")
        comparison = prospective.report(self.db)["recalibration"]
        self.assertTrue(comparison["complete"])
        self.assertEqual(comparison["previous"]["n"], 500)
        self.assertEqual(len(comparison["accuracy_delta_ci95"]), 2)
