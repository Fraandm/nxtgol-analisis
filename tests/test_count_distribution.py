"""Controles para la integración de remates, faltas, tarjetas, córners y paradas."""

import unittest
import numpy as np
from sofascore import count_distribution as cd, simulation as sim


def inputs():
    data = dict(teams={}, standings={}, match=dict(tournament=dict(id=999999)))
    for side in ("home", "away"):
        row = dict(
            goals_for=1,
            goals_against=1,
            shots=15,
            shots_against=11,
            shots_on_target=4,
            shots_on_target_against=3,
            corners=5,
            corners_against=4,
            cards=3,
            fouls=12,
            stats_available=True,
        )
        data["teams"][side] = dict(
            name=side, matches=[dict(row, home=bool(i % 2)) for i in range(10)]
        )
        data["standings"][side] = dict(
            matches=10, points_per_game=1.3, goal_difference_per_game=0.2, position=9
        )
    return data


class IntegratedCountTests(unittest.TestCase):
    def test_seed_independence_and_sample_agreement(self):
        for basic in (False, True):
            data = inputs()
            if not basic:
                data["match"]["tournament"]["id"] = 17
            for actual in (
                None,
                dict(
                    status="live",
                    minute=40,
                    score="2-0",
                    home=dict(
                        shots=9, shots_on_target=4, corners=3, cards=1, saves=1, fouls=4
                    ),
                    away=dict(
                        shots=7, shots_on_target=3, corners=1, cards=3, saves=2, fouls=5
                    ),
                ),
            ):
                data["actual"] = actual
                result = sim.run_simulation(data, 80000, 391)
                summary = result.summary()
                small = sim.simulate_match(data, 1000, 125)
                self.assertEqual(summary["probabilities"], small["probabilities"])
                self.assertEqual(summary["teams"], small["teams"])
                self.assertEqual(summary["totals"], small["totals"])
                for s in ("total", "home", "away"):
                    if s == "total":
                        over = summary["probabilities"]["over_under"]
                        percentiles = summary["totals"]["percentiles"]
                    else:
                        over = summary["teams"][s]["over_under"]
                        percentiles = summary["teams"][s]["percentiles"]
                    for k, levels in over.items():
                        values = result.samples[s + "_" + k]
                        for t, p in levels.items():
                            self.assertAlmostEqual(p["over"] + p["under"], 1)
                            self.assertAlmostEqual(
                                p["over"], np.mean(values > float(t)), delta=0.01
                            )
                    for k, p in percentiles.items():
                        v = result.samples[s + "_" + k]
                        for label, prob in (
                            ("p10", 0.1),
                            ("median", 0.5),
                            ("p90", 0.9),
                            ("p99", 0.99),
                        ):
                            self.assertLessEqual(np.mean(v < p[label]), prob + 0.01)
                            self.assertGreaterEqual(np.mean(v <= p[label]), prob - 0.01)

    def test_full_time_is_degenerate(self):
        data = inputs()
        data["actual"] = dict(
            status="live",
            minute=90,
            score="2-1",
            home=dict(
                shots=12, shots_on_target=5, saves=0, corners=4, fouls=9, cards=2
            ),
            away=dict(
                shots=9, shots_on_target=3, saves=4, corners=8, fouls=15, cards=4
            ),
        )
        result = sim.run_simulation(data, 10000, 17)
        s = result.summary()
        for k, v in s["totals"]["mean"].items():
            self.assertTrue(np.all(result.samples["total_" + k] == v))
            self.assertTrue(all(x == v for x in s["totals"]["percentiles"][k].values()))
            for line, p in s["probabilities"]["over_under"][k].items():
                self.assertEqual(p["over"], float(v > float(line)))

    def test_extreme_convergence(self):
        m = sim.build_model(inputs())
        m["neural"].pop("attack_model", None)
        m["home"].update(shots=28, shots_on_target_p=0.5, cards=5, corners=10, fouls=24)
        m["away"].update(shots=5, shots_on_target_p=0.2, cards=1, corners=2, fouls=6)
        for key in ("shots", "corners", "cards", "fouls"):
            m["home"]["dispersion"][key] = 2
            m["away"]["dispersion"][key] = 45
        args = (m, None, sim.OVER_UNDER_LINES, sim.TEAM_SAVE_LINES)
        a, b, c = cd.markets(*args)
        x, y, z = cd.markets(*args, order=40, beta_order=12)
        for standard, fine in ((a, x), (b, y)):
            for k in standard:
                for t, p in standard[k].items():
                    self.assertAlmostEqual(p["over"], fine[k][t]["over"], delta=0.00011)
