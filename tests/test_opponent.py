"""El nivel del rival solo se utiliza después de cerrar la fecha."""

import unittest
from unittest.mock import patch
from datetime import date
import numpy as np
from training.opponent import panel


class TestOpponent(unittest.TestCase):
    def test_no_lookahead(self):
        def sample(day, home, away, goals):
            row = {s + k: 1 for s in "HA" for k in ("S", "ST", "F", "C", "Y", "R")}
            return dict(
                day=date(2007, 8, day), home=home, away=away, hg=goals, ag=0, row=row
            )

        def run(y):
            records = [
                sample(1, "A", "B", y),
                sample(1, "C", "D", 0),
                sample(2, "A", "C", 1),
                sample(3, "D", "C", 1),
            ]
            with (
                patch("training.opponent.fetch"),
                patch("training.opponent.games", return_value=records),
            ):
                return np.stack([r[3] for r in panel("SC0", 8)])

        a, b = run(0), run(4)
        np.testing.assert_array_equal(a[:2], b[:2])
        self.assertFalse(np.array_equal(a[2], b[2]))
        self.assertFalse(np.array_equal(b[3, 0], b[3, 1]))
        self.assertTrue(np.isfinite(b).all())
