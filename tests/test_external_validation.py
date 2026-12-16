"""Controles de la reserva externa."""

import unittest

from training.validate_weight import replay, summary


class ExternalValidationTests(unittest.TestCase):
    def test_same_day_score_cannot_change_other_standings(self):
        def game(home, away, goals):
            row = dict(HomeTeam=home, AwayTeam=away, Time="15:00", FTHG=goals, FTAG=0)
            for key in "HS AS HST AST HC AC HF AF HY AY HR AR".split():
                row[key] = 1
            return row

        def forecast(goals):
            games = [
                ("2026-11-09", game("A", "C", 0)),
                ("2026-11-09", game("B", "D", 0)),
                ("2026-11-16", game("A", "B", goals)),
                ("2026-11-16", game("C", "D", 1)),
            ]
            rows = list(replay(games, dict(A=-1, B=-2, C=-3, D=-4), -1))
            return rows[1][1]

        self.assertEqual(forecast(0), forecast(3))
        self.assertEqual(forecast(3)["standings"]["home"]["position"], 1)

    def test_pairing_and_delta_direction(self):
        rows = [
            ("A", "2026-11-16", [[1, 2, 3], [0, 2, 4]]),
            ("A", "2026-11-17", [[3, 4, 5], [2, 4, 6]]),
            ("B", "2026-11-17", [[2, 3, 4], [1, 3, 5]]),
        ]
        report = summary(rows)
        self.assertEqual(report["blocks"], 2)
        self.assertEqual(report["interval95"], [[-1, 0, 1], [-1, 0, 1]])
