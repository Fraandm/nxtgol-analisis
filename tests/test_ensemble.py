import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np

from sofascore import ensemble as e
from training.train_ensemble import beats, load_rows, write_json


class EnsembleTests(unittest.TestCase):
    def setUp(self):
        rows = [dict(date=f"2026-11-{d:02d}", goals_for=2, goals_against=1,
                     shots=12, shots_against=14, home=False, opponent="Barcelona")
                for d in range(15, 29, 2)]
        self.analysis = dict(match=dict(start_time="2026-12-01", tournament=dict(id=17),
                                      home_team=dict(name="Arsenal"), away_team=dict(name="Chelsea")),
                             teams={s: dict(matches=list(rows)) for s in e.SIDES})

    def test_normalized_and_calibrated(self):
        forecast = e.forecast(self.analysis, {})
        self.assertEqual(forecast["models"], 5)
        self.assertAlmostEqual(sum(forecast["winner"].values()), 1.)
        for probs in forecast["components"].values():
            self.assertAlmostEqual(sum(probs), 1.)
            self.assertGreaterEqual(min(probs), 0)
        self.assertEqual(forecast["context"]["rest"], [4, 4])
        self.assertEqual(forecast["context"]["trips_14d"], [6, 6])
        key = str(int(max(forecast["winner"].values())*10))
        hits, n = json.loads(e.MODEL.read_bytes())["confidence"][key]
        self.assertEqual(forecast["confidence"], hits/n if n >= 30 else None)
        json.dumps(forecast, allow_nan=False)

    def test_sensitivity_recomputes_the_same_model(self):
        result = e.forecast(self.analysis, {})
        effects = result["drivers"]
        self.assertEqual(len(effects), 9)
        magnitude = [max(map(abs, row["delta"])) for row in effects]
        self.assertEqual(magnitude, sorted(magnitude, reverse=True))
        for item in effects:
            self.assertAlmostEqual(sum(item["delta"]), 0.)
        model = json.loads(e.MODEL.read_bytes())
        forms = [e.form(self.analysis["teams"][key]["matches"], e.day("2026-12-01"),
                        model["ratings"]) for key in e.SIDES]
        vector = e.features(*forms, 0, [0.]*3, [0]*3)
        equal = e.blend(e.components(vector, model)[0], model, "17")
        observed = next(row["delta"] for row in effects if row["label"] == "Diferencia Elo")
        np.testing.assert_allclose(observed, np.array(list(result["winner"].values()))-equal)

    def test_sixth_component_with_zero_padded_legacy_weights(self):
        original = e.forecast(self.analysis, {})
        model = json.loads(e.MODEL.read_bytes())
        model.update(strength_v2=True, linear=[np.zeros((3, 8)).tolist(), [0, 0, 1]])
        model["mean"].extend([0.] * 3)
        model["std"].extend([1.] * 3)
        model["nn"][0][0].extend([[0.] * len(model["nn"][0][0][0])] * 3)
        for matrix in model["bayes"][:2]:
            for row in matrix:
                row.extend([1.] * 3)
        for blend in [model["global"], *model["leagues"].values()]:
            blend["weights"] = [v * .8 for v in blend["weights"]] + [.2]
        with patch.object(e, "_read", return_value=model):
            new = e.forecast(self.analysis, {})
        self.assertEqual(new["models"], 6)
        self.assertEqual(len(new["drivers"]), 10)
        for name, probs in original["components"].items():
            np.testing.assert_allclose(new["components"][name], probs)
        self.assertGreater(new["components"]["Fuerza relativa"][2], .5)
        self.assertAlmostEqual(sum(new["winner"].values()), 1.)

    def test_no_future_outcome(self):
        baseline = e.forecast(self.analysis, {})
        self.analysis["teams"]["home"]["matches"].insert(
            0, dict(date="2026-12-01", goals_for=25, goals_against=0))
        self.analysis["match"]["home_score"] = 25
        self.assertEqual(e.forecast(self.analysis, {}), baseline)
        self.analysis["match"]["start_time"] = "2025-12-01"
        self.assertEqual(e.forecast(self.analysis, {})["models"], 0)

    def test_lineup_sensitivity(self):
        self.analysis["lineups"] = {
            side: dict(players=[dict(name=str(i), market_value=1000+i) for i in range(11)],
                       missing_players=[dict(name="P", market_value=4000)]) for side in e.SIDES}
        result = e.forecast(self.analysis, {})
        players = result["context"]["players"]["home"]
        self.assertEqual(len(players), 12)
        self.assertTrue(players[-1]["missing"])
        self.assertTrue(np.isfinite(players[-1]["delta"]))
        self.assertNotEqual(players[-1]["delta"], 0)

    def test_importance(self):
        self.assertEqual(e.importance({"round_name": "Cuartos de final"},
                         dict(home=dict(position=1, matches=30), away=dict(position=18, matches=29))), [1, 1, -1])

    def test_promotion_needs_three_improvements_and_sample(self):
        ref = dict(n=500, accuracy=.5, brier=.6, log_loss=1.)
        better = dict(n=500, accuracy=.51, brier=.58, log_loss=.99)
        self.assertTrue(beats(better, ref))
        for k in ("accuracy", "brier", "log_loss"):
            self.assertFalse(beats({**better, k: ref[k]}, ref))
        self.assertFalse(beats(dict(better, n=499), dict(ref, n=499)))

    def test_replay_uses_incumbent_ratings_and_tracks_last_result(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            games = [
                dict(id=d, date=f"2026-01-{d:02d}", home_team="A", away_team="B",
                     home_score=2, away_score=0, tournament_id=17, season_id=1,
                     home=dict(date=f"2026-01-{d:02d}", goals_for=2, goals_against=0, opponent="B"),
                     away=dict(date=f"2026-01-{d:02d}", goals_for=0, goals_against=2, opponent="A"))
                for d in range(1, 5)
            ]
            games.append(dict(games[-1], id=5, date="2026-01-05", home_team="C"))
            (folder/"dataset.jsonl").write_text("\n".join(map(json.dumps, games)), encoding="utf8")
            for name in ("dataset_extra", "lineups"):
                (folder/(name+".jsonl")).touch()
            rows, _, incumbent, last_result = load_rows(folder, dict(ratings=dict(A=100, B=-50)))
            self.assertEqual(len(rows), 1)
            self.assertEqual(incumbent[0][18], 150)
            self.assertNotEqual(rows[0][2][18], incumbent[0][18])
            self.assertEqual(last_result, e.day("2026-01-05"))
            replay, _, extended, _ = load_rows(
                folder, dict(ratings=dict(A=100, B=-50), strength_v2=True),
                freeze_from=e.day("2026-01-02"), through=e.day("2026-01-04"))
            vector = replay[0][2]
            self.assertEqual(len(vector), 28)
            self.assertEqual(len(extended[0]), 28)
            self.assertLess(vector[18], rows[0][2][18])
            self.assertAlmostEqual(vector[27], vector[25] - vector[26])

    def test_nonfinite_artifact_leaves_previous_file_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"model.json"
            write_json(path, {"version": "incumbent"})
            with self.assertRaises(ValueError):
                write_json(path, {"weight": float("nan")})
            self.assertEqual(json.loads(path.read_bytes()), {"version": "incumbent"})
            self.assertEqual(list(path.parent.iterdir()), [path])
