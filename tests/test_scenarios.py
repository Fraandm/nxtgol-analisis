import math
import unittest

from sofascore.scenarios import compare


class ScenarioTests(unittest.TestCase):
    def test_independent_halves_intervals_and_joint_events(self):
        case = compare(dict(home=2, away=1, configs=[{}, {}]))["cases"][0]
        full, first, second = case["periods"]
        self.assertAlmostEqual(sum(full["winner"]), 1)
        self.assertAlmostEqual(sum(full["distribution"]), 1)
        self.assertAlmostEqual(sum(full["combined"]), 1 - math.exp(-3) * 8.5)
        self.assertAlmostEqual(full["both"], (1-math.exp(-2))*(1-math.exp(-1))-2*math.exp(-3))
        self.assertAlmostEqual(first["distribution"][0] * second["distribution"][0], math.exp(-3))
        for (low, high), coverage in zip(full["intervals"], (.5, .8, .95)):
            self.assertGreaterEqual(sum(full["distribution"][low:high+1]), coverage)

    def test_event_only_affects_remaining_minutes(self):
        ref, red, injury = compare(dict(home=2, away=1, configs=[
            dict(event="red", minute=45, impact=-40),
            dict(event="injury", side=1, impact=-20, minute=90),
        ]))["cases"]
        self.assertEqual(red["periods"][1], ref["periods"][1])
        self.assertLess(red["periods"][2]["rates"][0], ref["periods"][2]["rates"][0])
        self.assertGreater(red["periods"][2]["rates"][1], ref["periods"][2]["rates"][1])
        self.assertEqual(injury["periods"], ref["periods"])
        self.assertGreater(dict(red["drivers"])["event"], 0)

    def test_lineup_and_pace(self):
        _, a, b = compare(dict(home=1, away=1, configs=[
            dict(event="lineup", impact=20), dict(pace=80, share=50)
        ]))["cases"]
        self.assertAlmostEqual(a["periods"][0]["rates"][0], 1.2)
        self.assertEqual(b["periods"][1]["rates"], [.4, .4])

    def test_invalid_input(self):
        for bad in (None, dict(minute=-1), dict(event="bad"), dict(impact=float("nan"))):
            with self.assertRaises(ValueError):
                compare(dict(home=2, away=1, configs=[{}, bad]))
