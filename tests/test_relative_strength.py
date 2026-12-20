import unittest
from datetime import date, timedelta

from sofascore.relative_strength import relative_strength


class RelativeStrengthTests(unittest.TestCase):
    today = date(2026, 12, 1)
    ratings = {"strong": 200, "weak": -200, "equal": 0}

    def result(self, age=1, opponent="equal", home=False, score=(1, 0)):
        return {
            "date": (self.today - timedelta(days=age)).isoformat(),
            "opponent": opponent,
            "home": home,
            "goals_for": score[0],
            "goals_against": score[1],
        }

    def strength(self, rows, team_rating=0):
        return relative_strength(rows, self.today.toordinal(), self.ratings, team_rating)

    def test_venue_and_bounded_margin(self):
        def evaluate(goals, home=False):
            return relative_strength([self.result(score=(goals, 0))], self.today.toordinal(),
                                     self.ratings, 0, target_home=home)
        self.assertGreater(evaluate(1), evaluate(1, home=True))
        self.assertGreater(evaluate(3), evaluate(1))
        self.assertEqual(evaluate(3), evaluate(9))

    def test_residual_accounts_for_opponent_team_and_venue(self):
        strong_away = self.strength([self.result(opponent="strong")])
        weak_away = self.strength([self.result(opponent="weak")])
        strong_home = self.strength([self.result(opponent="strong", home=True)])
        self.assertGreater(strong_away, weak_away)
        self.assertGreater(strong_away, strong_home)
        self.assertGreater(strong_away, self.strength([self.result(opponent="strong")], 100))
        self.assertLess(strong_away, 0.2)
        self.assertAlmostEqual(self.strength([self.result(home=None, score=(1, 1))]), 0)
        self.assertLess(self.strength([self.result(score=(0, 1))]), 0)

    def test_recency_shrinkage_and_window(self):
        recent = self.result()
        older = self.result(age=31)
        self.assertGreater(self.strength([recent]), self.strength([older]))
        self.assertGreater(self.strength([recent, older]), self.strength([recent]))
        latest = [self.result(age=age) for age in range(1, 11)]
        self.assertAlmostEqual(self.strength(latest), self.strength([
            self.result(age=11, score=(0, 5)), *reversed(latest)
        ]))

    def test_unusable_and_concurrent_results_are_ignored(self):
        self.assertEqual(self.strength([
            self.result(age=0), self.result(age=-1), self.result(opponent="unknown"),
            self.result(score=(None, None)), self.result(score=(float("nan"), 0)),
            {**self.result(), "date": "invalid"},
        ]), 0)
        self.assertEqual(self.strength([]), 0)
