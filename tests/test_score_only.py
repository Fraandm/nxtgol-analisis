import os
from unittest.mock import patch
import unittest
import numpy as np
from sofascore import simulation, score_only


def sample():
    data = dict(
        teams={},
        standings={},
        match=dict(
            tournament=dict(id=999999),
            start_timestamp=1797724800,
            status_type="notstarted",
        ),
    )
    for s in ("home", "away"):
        data["teams"][s] = dict(
            matches=[
                dict(
                    goals_for=i % 3,
                    goals_against=(i + 1) % 2,
                    home=bool(i % 2),
                    stats_available=False,
                )
                for i in range(8)
            ]
        )
        data["standings"][s] = dict(
            matches=8, points_per_game=1.4, goal_difference_per_game=0.2, position=9
        )
    return data


class ScoreOnlyTests(unittest.TestCase):
    def test_missing_is_not_zero(self):
        d = sample()
        self.assertTrue(score_only.eligible(d))
        d["teams"]["home"]["matches"][0]["shots"] = 0
        self.assertFalse(score_only.eligible(d))
        d = sample()
        d["match"]["tournament"]["id"] = 16
        self.assertFalse(score_only.eligible(d))
        d = sample()
        d["teams"]["away"]["matches"] = d["teams"]["away"]["matches"][:4]
        self.assertIsNone(score_only.design(d))

    @patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1")
    def test_table_and_form(self):
        d = sample()
        for mode in ["table", "form"]:
            if mode == "form":
                d.pop("standings")
            model = simulation.build_model(d)
            self.assertEqual(model["neural"]["input"], mode)
            rates = score_only.rates(score_only.design(d), score_only.parameters())
            for s, v in zip(("home", "away"), rates):
                b = model[s]
                self.assertAlmostEqual(
                    v, b["shots"] * b["shots_on_target_p"] * b["conversion"]
                )
            result = simulation.run_simulation(d, 50000, 42)
            summary = result.summary()
            self.assertNotIn("experimental_1x2", summary)
            for s in ("home", "away"):
                self.assertTrue(
                    (
                        result.samples[s + "_goals"]
                        <= result.samples[s + "_shots_on_target"]
                    ).all()
                )
            self.assertAlmostEqual(
                summary["probabilities"]["winner"]["draw"],
                np.mean(result.samples["home_goals"] == result.samples["away_goals"]),
                delta=0.012,
            )

    def test_preserve_full_model(self):
        d = sample()
        for row in d["teams"]["home"]["matches"]:
            row["cards"] = 1
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
            original = simulation.build_model(d)
        self.assertNotIn("attack_model", original["neural"])
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            new = simulation.build_model(d)
            for k in ("cards", "corners", "fouls"):
                for side in ("home", "away"):
                    self.assertAlmostEqual(original[side][k], new[side][k], delta=0.001)
            for status in ("live", "finished"):
                d["match"]["status_type"] = status
                self.assertNotIn("attack_model", simulation.build_model(d)["neural"])
