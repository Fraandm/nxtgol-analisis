"""Controles de la recalibración y de la separación temporal."""
from collections import Counter
import os
import unittest
from unittest.mock import patch

import numpy as np

from sofascore import experimental_strength as exp, simulation, simulation_cache
from training.train_experimental_strength import evidence


def sample():
    data = dict(teams={}, standings={}, match={"status_type":"notstarted","tournament":{"id":999999}})
    for side in ("home","away"):
        data["teams"][side] = dict(matches=[dict(goals_for=1,goals_against=1,home=bool(i%2),
            shots=10,shots_against=10,shots_on_target=3,shots_on_target_against=3,
            corners=4,corners_against=4,fouls=10,cards=2) for i in range(8)])
        data["standings"][side] = dict(matches=8,points_per_game=1.25,
                                        goal_difference_per_game=0,position=8)
    return data


class StrengthTests(unittest.TestCase):
    def test_adjustment(self):
        data = sample()
        model = simulation.build_model(data)
        joint = exp.gd.joint_scores(model,1)
        np.testing.assert_allclose(exp.adjusted_scores(data,model,joint,np.zeros(12)),joint)
        after = exp.adjusted_scores(data,model,joint,exp.parameters())
        self.assertAlmostEqual(after.sum(),1)
        self.assertTrue((after>=0).all())
        self.assertAlmostEqual(after[0,0]/after[1,1],joint[0,0]/joint[1,1])
        initial = np.tril(after,-1).sum()
        data["standings"]["home"].update(points_per_game=2.1,goal_difference_per_game=1.2)
        stronger = exp.adjusted_scores(data,model,joint,exp.parameters())
        self.assertGreater(np.tril(stronger,-1).sum(),initial)

    def test_missing_and_live(self):
        data = sample()
        model = simulation.build_model(data)
        joint = exp.gd.joint_scores(model,1)
        data["actual"] = {"status":"live"}
        self.assertIsNone(exp.forecast(data,model,joint,[]))
        data.pop("actual")
        data["standings"]["away"]["matches"] = 4
        self.assertIsNone(exp.forecast(data,model,joint,[]))

    def test_preview_only(self):
        data = sample()
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="0"):
            key = simulation_cache.fingerprint(data,1000,42)
            base = simulation.simulate_match(data,1000,42)
        with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
            self.assertNotEqual(key,simulation_cache.fingerprint(data,1000,42))
            preview = simulation.simulate_match(data,1000,42)
        self.assertNotIn("experimental_1x2",base)
        self.assertEqual(base["probabilities"],preview["probabilities"])
        self.assertAlmostEqual(sum(preview["experimental_1x2"]["winner"].values()),1)

    def test_no_same_day_leakage(self):
        games = [dict(id=str(i),league="test",date="2026-11-%02dT12:00Z"%min(i,6),
                      home=["1",1,8,2,3,10],away=["2",0,4,2,1,8]) for i in range(1,8)]
        games[5]["away"][1]=9
        rows = list(evidence(games,{"test"},"2026-11-06","2026-11-06",Counter()))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0][1],rows[1][1])
        self.assertEqual(rows[1][1]["standings"]["home"]["matches"],5)
