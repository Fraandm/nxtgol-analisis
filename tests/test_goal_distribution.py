"""Contrastes analíticos del cálculo de marcadores, sin datos externos."""
import math
import unittest

import numpy as np

from sofascore import goal_distribution as gd


def team(shots, target, conversion, dispersion=8.0):
    return dict(shots=shots, shots_on_target_p=target, conversion=conversion,
                dispersion={"shots": dispersion})


class GoalDistributionTests(unittest.TestCase):
    def setUp(self):
        self.model = dict(home=team(15, .4, .3), away=team(10, .32, .25), neural={})

    def test_quadrature_moments(self):
        x, w = gd._tempo(12)
        self.assertAlmostEqual(w @ x, 1)
        self.assertAlmostEqual(w @ (x-1)**2, 1/8)
        for p in (.01, .15, .45, .99):
            x, w = gd._beta(p, 22, 8)
            self.assertAlmostEqual(w @ x, p)
            self.assertAlmostEqual(w @ (x-p)**2, p*(1-p)/23)

    def test_joint_preserves_shared_tempo(self):
        joint = gd.joint_scores(self.model, 1)
        h, a = np.indices(joint.shape)
        self.assertAlmostEqual((joint*h).sum(), 1.8, places=6)
        self.assertAlmostEqual((joint*a).sum(), .8, places=6)
        self.assertAlmostEqual((joint*(h-1.8)*(a-.8)).sum(), 1.8*.8/8, places=6)
        reverse = dict(self.model, home=self.model["away"], away=self.model["home"])
        np.testing.assert_allclose(joint, gd.joint_scores(reverse, 1).T, atol=1e-12)

    def test_poisson_closed_form(self):
        self.model["neural"]["attack_model"] = "basic_poisson_v1"
        joint = gd.joint_scores(self.model, .5)
        self.assertAlmostEqual(joint[0, 0], math.exp(-1.3), places=10)
        self.assertAlmostEqual(joint[2, 1], math.exp(-1.3)*.9**2*.4/2, places=10)
        p = gd.markets(joint, dict(home=1, away=0), [1.5])
        self.assertEqual(p["btts"], round(1 - math.exp(-.4), 4))
        self.assertEqual(p["goals"]["1.5"]["under"], round(math.exp(-1.3), 4))
        self.assertEqual(p["clean_sheets"]["away"], 0)

    def test_high_score_is_not_a_draw_in_overflow_bin(self):
        p = gd.markets(gd.joint_scores(self.model, 0), dict(home=6, away=8), [2.5])
        self.assertEqual(p["winner"], dict(home=0, draw=0, away=1))
        self.assertEqual(p["win_margins"]["away"]["two_plus"], 1)
        self.assertEqual(p["score_matrix"]["probabilities"][6][6], 1)
        self.assertEqual(p["scorelines"][0]["score"], "6-8")
        self.assertEqual(p["btts"], 1)
        self.assertEqual(p["goals"]["2.5"]["over"], 1)

    def test_convergence_and_rounding(self):
        for block in (team(24, .5, .39, 3), team(4, .18, .07, 20)):
            self.model["home"] = block
            default = gd.joint_scores(self.model, 1)
            reference = gd.joint_scores(self.model, 1, 24, 16)
            for f in (np.trace, lambda j: np.tril(j, -1).sum()):
                self.assertAlmostEqual(f(default), f(reference), delta=2e-5)
            p = gd.markets(default, dict(home=0, away=0), [2.5])
            self.assertAlmostEqual(sum(p["winner"].values()), 1)
