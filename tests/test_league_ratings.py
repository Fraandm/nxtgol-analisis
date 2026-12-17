"""Comprobar actualización del rating y corte temporal con equipos ficticios."""
from datetime import date
import unittest
from unittest.mock import patch

import numpy as np

from sofascore.league_ratings import Ratings, probabilities
from training.train_league_ratings import replay


class RatingTests(unittest.TestCase):
    def test_adjusts_for_opponents(self):
        state = Ratings()
        day=date(2024,3,12)
        state.rating["A"] += .5
        state.rating["B"] -= .5
        state.close(day,[dict(home=["X",2],away=["A",0]),dict(home=["Y",2],away=["B",0])])
        self.assertTrue(np.all(state.rating["X"]>state.rating["Y"]))
        state.season="a"
        previous=state.rating["X"].copy()
        state.opening("b",date(2024,8,12),["X","Y"])
        self.assertTrue(np.all(state.rating["X"]<previous))

    def test_no_same_day_updates(self):
        day=date(2026,1,1)
        batch=[dict(home=["A",k],away=["B",0],day=day,season="2026") for k in [3,1]]
        with patch("training.train_league_ratings.games",return_value=batch):
            rows=list(replay("XX",day,date(2026,2,1)))
        for a,b in zip(rows[0][1],rows[1][1]):
            np.testing.assert_array_equal(a,b)

    def test_normalization(self):
        state=Ratings()
        params={"win":[.4,.2,.3,.1,.1,.1],"draw":[-.2,-.1,.1,.1]}
        p=probabilities(*state.signals("L","V"),params)
        self.assertAlmostEqual(p.sum(),1.)
        self.assertGreater(p[0],p[2])
        state.rating["V"]+=3
        q=probabilities(*state.signals("L","V"),params)
        self.assertGreater(q[2],q[0])
        self.assertLess(q[1],p[1])
