"""Controles de integridad para el historial de entrenamiento."""

import unittest

import numpy as np

from tests import test_training
from tests.test_training import match_record


class TrainingQualityTests(unittest.TestCase):
    _build = test_training.TrainingDataTests._build

    def test_simultaneous_fixtures_have_same_prematch_table_in_any_order(self):
        def other_game(event, timestamp, goals):
            return dict(match_record(event, timestamp, 10783, goals, 0),
                        home_team_id=3, away_team_id=4)

        previous = [
            match_record(1, 1000, 10783), other_game(2, 1000, 1),
            match_record(3, 2000, 10783), other_game(4, 2000, 1),
        ]
        target = match_record(5, 3000, 10783)
        simultaneous = other_game(6, 3000, 4)
        first = self._build(previous + [target, simultaneous])[0][0]
        second = self._build(previous + [simultaneous, target])[0][1]
        np.testing.assert_array_equal(first, second)

    def test_duplicate_fixture_does_not_change_history(self):
        game = match_record(1, 1000, 10783)
        _, _, times, meta = self._build([
            game, dict(game, id=2), match_record(3, 2000, 10783),
        ])
        self.assertEqual(times, [])
        self.assertEqual(len(meta["elo_history"]["1"]), 2)

    def test_bad_records_do_not_enter_history(self):
        game = match_record(1, 1000, 10783)
        invalid = [
            dict(game, timestamp=float("nan")),
            dict(game, home_score=None),
            dict(game, home=dict(game["home"], shots=float("inf"))),
            dict(game, home=dict(game["home"], corners=-1)),
            dict(game, competition="International", tournament_name="Friendlies"),
        ]
        rows = [dict(row, id=i) for i, row in enumerate(invalid)]
        _, _, _, meta = self._build(rows)
        self.assertEqual(meta["elo_history"], {})
