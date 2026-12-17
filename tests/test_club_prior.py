import unittest
from pathlib import Path
import tempfile
from datetime import date
import numpy as np
from sofascore.club_prior import State, features, predict
from training.forward_club import store
from training.score_club import read
from training.validate_club_prior import params


class PriorTests(unittest.TestCase):
    def test_price_only_after_day(self):
        day = date(2018, 4, 4)
        states = [State(), State()]
        for s in states:
            s.open(17, day, ["A", "B"])

        def forecast(s):
            return predict(
                features(s.teams["A"], s.teams["B"], s.level),
                params()["history"]["coef"],
            )

        games = [
            dict(home="A", away="B", hg=0, ag=0, price=(gap, 0.0))
            for gap in (-1.0, 1.0)
        ]
        np.testing.assert_equal(forecast(states[0]), forecast(states[1]))
        for s, g in zip(states, games):
            s.close(day, [g])
        np.testing.assert_equal(states[0].teams["A"][:3], states[1].teams["A"][:3])
        self.assertGreater(forecast(states[1])[0], forecast(states[0])[0])
        self.assertAlmostEqual(forecast(states[0]).sum(), 1)

    def test_batch_permutation(self):
        day = date(2016, 2, 3)
        games = [
            dict(home="A", away="B", hg=1, ag=0, price=None),
            dict(home="C", away="D", hg=0, ag=2, price=(0.7, 0.3)),
        ]
        states = [State(), State()]
        for s, b in zip(states, [games, games[::-1]]):
            s.open(15, day, "ABCD")
            s.close(day, b)
        np.testing.assert_allclose(states[0].level, states[1].level)
        for t in "ABCD":
            np.testing.assert_allclose(states[0].teams[t], states[1].teams[t])

    def test_freeze(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "future.json"
            self.assertFalse(store(path, dict(kickoff="2000-01-01T12:00Z")))
            self.assertTrue(store(path, dict(kickoff="2999-01-01T12:00Z")))
            before = path.read_bytes()
            self.assertFalse(store(path, dict(kickoff="2999-01-02T12:00Z")))
            self.assertEqual(before, path.read_bytes())

    def test_full_archive(self):
        self.assertEqual(len(read()), 39)

    def test_counts_require_same_score_and_unique_fixture(self):
        from unittest.mock import patch
        from training.score_club import score_counts

        r = read()[0]
        row = dict(
            Div=r["code"],
            Date="18/12/2026",
            HomeTeam=r["home"],
            AwayTeam=r["away"],
            FTHG="1",
            FTAG="0",
        )
        self.assertEqual(r["kickoff"][:10], "2026-12-18")
        row.update({k: "3" for k in "HS AS HST AST HY AY HR AR HF AF HC AC".split()})
        with patch("training.score_club.load", return_value=([row], "hash")):
            self.assertEqual(score_counts([r], {r["id"]: [0, 1]}), {})
            got = score_counts([r], {r["id"]: [1, 0]})
            self.assertEqual(got["shots"]["n"], 1)
            self.assertAlmostEqual(
                got["shots"]["v212"]["mae"], abs(6 - r["counts"]["shots"]["v212"])
            )
        with patch("training.score_club.load", return_value=([row, row], "hash")):
            self.assertEqual(score_counts([r], {r["id"]: [1, 0]}), {})
