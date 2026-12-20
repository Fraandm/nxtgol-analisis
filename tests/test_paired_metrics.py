import math
import unittest

from sofascore.paired_metrics import summarize


def item(match_id, day=0, score=(2, 1), base_version="b1", version="c1"):
    kickoff = day * 86400 + 60
    return dict(
        id=match_id, kickoff=kickoff, score=score, p=[.8, .1, .1],
        versions=[
            dict(role="base", version=base_version, created=kickoff - 1, p=[.9, .05, .05]),
            dict(role="candidate", base_version=base_version, version=version,
                 created=kickoff - 10, base=[.2, .3, .5], p=[.6, .3, .1]),
        ],
    )


class PairedMetricsTests(unittest.TestCase):
    def test_probability_bias_is_distinct_from_favorite_frequency(self):
        row = item(1, score=(1, 1))
        row["versions"][1]["p"] = [.1, .7, .2]
        group, = summarize([row, row, item(2), item(3, score=None)])
        home, draw, away = group["outcomes"]
        self.assertEqual([home["observed"], draw["observed"], away["observed"]], [1, 1, 0])
        self.assertEqual(draw["base"]["picks"], 0)
        self.assertAlmostEqual(draw["base"]["bias"], -.2)
        self.assertEqual(draw["candidate"]["hits"], 1)
        self.assertAlmostEqual(draw["candidate"]["probability"], .5)
        for model in ("base", "candidate"):
            self.assertAlmostEqual(draw[model]["bias"], group[model]["draw_bias"])
            self.assertEqual(sum(r[model]["picks"] for r in group["outcomes"]), 2)
            self.assertEqual(sum(r[model]["hits"] for r in group["outcomes"]), 2 * group[model]["accuracy"])
        self.assertEqual(summarize([item(4, score=None)])[0]["outcomes"], [])

    def test_metrics_use_the_embedded_base_and_only_shared_fixtures(self):
        row = item(1)
        pending = item(2, score=None)
        uncovered = item(3, score=(0, 0))
        uncovered["versions"][1]["models"] = 0
        late = item(4)
        late["versions"][1]["created"] = late["kickoff"]
        missing_base = item(5)
        del missing_base["versions"][1]["base"]
        result, = summarize([row, row, pending, uncovered, late, missing_base])

        self.assertEqual((result["total"], result["verified"], result["pending"]), (2, 1, 1))
        self.assertEqual(result["base"]["accuracy"], 0)
        self.assertEqual(result["candidate"]["accuracy"], 1)
        self.assertAlmostEqual(result["base"]["brier"], .98)
        self.assertAlmostEqual(result["candidate"]["brier"], .26)
        self.assertAlmostEqual(result["candidate"]["log_loss"], -math.log(.6))
        self.assertAlmostEqual(result["base"]["draw_bias"], .3)
        self.assertAlmostEqual(result["delta"]["brier"], -.72)
        self.assertEqual(result["delta"]["accuracy"], 1)
        self.assertIsNone(result["accuracy_delta_ci95"])

    def test_exact_pairs_and_latest_valid_fixture(self):
        first = item(1)
        later = item(1)
        later["versions"][1].update(created=first["kickoff"] - 2, p=[.1, .3, .6])
        newer_base = item(1, base_version="b2", score=None)
        a, b = summarize([later, newer_base, first])
        self.assertEqual((a["base_version"], a["version"], a["total"]), ("b1", "c1", 1))
        self.assertEqual(a["candidate"]["accuracy"], 0)
        self.assertEqual((b["base_version"], b["version"], b["total"]), ("b2", "c1", 1))
        self.assertEqual(b["pending"], 1)
        self.assertIsNone(b["base"]["accuracy"])
        self.assertIsNone(b["delta"]["draw_bias"])

    def test_bootstrap_resamples_days_and_is_deterministic(self):
        rows = [item(index, day=index // 3, score=(2, 1) if index < 15 else (0, 1))
                for index in range(30)]
        result, = summarize(rows)
        self.assertEqual(result["verified_days"], 10)
        self.assertEqual(result["delta"]["accuracy"], 0)
        self.assertEqual(result["accuracy_delta_ci95"], [-.6, .6])
        self.assertEqual(summarize(reversed(rows)), [result])
        self.assertIsNone(summarize(rows[:-1])[0]["accuracy_delta_ci95"])
        one_day = [item(index) for index in range(30)]
        self.assertIsNone(summarize(one_day)[0]["accuracy_delta_ci95"])


if __name__ == "__main__":
    unittest.main()
