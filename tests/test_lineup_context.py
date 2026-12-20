import json
import unittest

from sofascore.normalize import normalize_lineups
from training.lineup_context import describe


class LineupContextTests(unittest.TestCase):
    def test_aggregates_normalized_lineups_without_individual_fields(self):
        def player(position, value, substitute=False):
            return {
                "player": {
                    "id": 123456789, "name": "Synthetic Name", "position": position,
                    "proposedMarketValueRaw": {"value": value},
                },
                "substitute": substitute,
                "statistics": {"goals": 9},
            }

        raw = {
            "confirmed": True,
            "home": {
                "players": [player("G", 10), player("D", 30), player("M", 20, True)],
                "missingPlayers": [player("F", 15), player("D", None), player(None, 5)],
            },
            "away": {"players": [player("M", 8)]},
        }
        analysis = {"lineups": normalize_lineups(raw, include_stats=True), "score": [9, 8]}
        context = describe(analysis)
        data = json.dumps(context, allow_nan=False)
        for excluded in ("Synthetic Name", "123456789", "statistics", "goals", "score"):
            self.assertNotIn(excluded, data)
        self.assertTrue(context["available"])
        self.assertIs(context["confirmed"], True)
        home = context["home"]
        self.assertEqual(home["players_count"], 3)
        self.assertEqual(home["starters"]["top_value_share"], 0.75)
        self.assertEqual(home["starters"]["by_position"]["defense"]["market_value"], 30)
        self.assertEqual(home["substitutes"]["by_position"]["midfield"]["market_value"], 20)
        self.assertEqual(home["missing"]["count"], 3)
        self.assertEqual(home["missing"]["valued_count"], 2)
        self.assertIsNone(home["missing"]["market_value"])
        self.assertEqual(home["missing"]["by_position"]["forward"]["market_value"], 15)
        self.assertEqual(home["missing"]["by_position"]["unknown"]["count"], 1)
        self.assertEqual(context["away"]["missing"]["count"], 0)

    def test_distinguishes_unavailable_lineup_from_absences_only(self):
        context = describe({"lineups": normalize_lineups({
            "confirmed": False,
            "home": {"missingPlayers": [{"player": {"position": "M"}}]},
        })})
        self.assertFalse(context["available"])
        self.assertIsNone(context["confirmed"])
        self.assertIsNone(context["home"]["starters"]["count"])
        self.assertEqual(context["home"]["missing"]["count"], 1)
        self.assertIsNone(context["away"]["missing"]["count"])
        self.assertEqual(describe({}), describe({"lineups": None}))

    def test_probable_and_invalid_value(self):
        context = describe({"lineups": {"confirmed": False, "home": {"players": [
            {"position": "M", "substitute": False, "market_value": float("nan")},
            {"position": "F", "market_value": 0},
        ]}}})
        self.assertIs(context["confirmed"], False)
        self.assertEqual(context["home"]["unknown_role_count"], 1)
        self.assertIsNone(context["home"]["starters"]["market_value"])
        self.assertIsNone(context["home"]["missing"]["count"])
        json.dumps(context, allow_nan=False)
