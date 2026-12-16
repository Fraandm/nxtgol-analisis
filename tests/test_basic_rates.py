"""Pruebas de entrada, coherencia de marcadores y selección del modelo."""
import unittest

import numpy as np

from sofascore import basic_rates, neural, simulation, simulation_cache


def example():
    row = dict(goals_for=1, goals_against=2, shots=12, shots_against=13,
               shots_on_target=4, shots_on_target_against=5, corners=4,
               corners_against=6, home=True, cards=2, fouls=11)
    return dict(match={"tournament": {"id": 999999}},
                standings={side: dict(matches=12, points_per_game=1.2,
                                       goal_difference_per_game=-.2, position=10)
                           for side in ("home","away")},
                teams={side: dict(matches=[dict(row,event_id=i) for i in range(10)])
                       for side in ("home","away")})


class BasicRatesTests(unittest.TestCase):
    def test_eligibility(self):
        data = example()
        self.assertEqual(basic_rates.features(data).shape, (2,22))
        for tournament in (17, 851, 16, None, -1):
            data["match"]["tournament"]["id"] = tournament
            self.assertIsNone(basic_rates.features(data))
        data = example()
        data["lineups"] = {"home": {"players": [{"id": 1, "substitute": False}]}}
        self.assertIsNone(basic_rates.features(data))
        data = example()
        data["teams"]["home"]["matches"] = data["teams"]["home"]["matches"][:4]
        self.assertIsNone(basic_rates.features(data))

    def test_richer_data_invalidates_cache(self):
        data = example()
        key = simulation_cache.fingerprint(data, 1000, 42)
        data["teams"]["home"]["matches"][0]["xg_for"] = 0.0
        self.assertIsNone(basic_rates.features(data))
        self.assertNotEqual(key, simulation_cache.fingerprint(data, 1000, 42))

    @unittest.skipUnless(neural.MODEL_PATH.exists(), "Sin modelo")
    def test_incomplete_standings(self):
        data = example()
        data["standings"]["away"].update(matches=None, position=None,
                                         goal_difference_per_game=None, points_per_game=None)
        self.assertNotIn("attack_model", simulation.build_model(data)["neural"])

    @unittest.skipUnless(neural.MODEL_PATH.exists(), "Sin modelo")
    def test_sampling(self):
        data = example()
        result = simulation.run_simulation(data, 30000, 23)
        self.assertEqual(result.model["neural"]["attack_model"], "basic_poisson_v1")
        for side in ("home","away"):
            s = result.samples
            self.assertTrue(np.all(s[side+"_goals"] <= s[side+"_shots_on_target"]))
            self.assertTrue(np.all(s[side+"_shots_on_target"] <= s[side+"_shots"]))
            self.assertAlmostEqual(result.model[side]["goals"], s[side+"_goals"].mean(), delta=.04)
        data["use_neural"] = False
        self.assertFalse(simulation.build_model(data)["neural"]["applied"])
