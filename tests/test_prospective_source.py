import unittest
from unittest.mock import Mock, patch

from sofascore.exceptions import NotFoundError
from training.prospective_source import FixtureVoided, Source


class SourceTests(unittest.TestCase):
    @patch("training.prospective_source.upcoming.list_upcoming")
    def test_schedule_utc_and_normalized(self, listing):
        extractor = Mock()
        listing.return_value = [{
            "id": 1, "start_timestamp": 123, "status_type": "notstarted",
            "tournament": {"id": 17, "category_id": 1},
            "home_team": {"name": "A"}, "away_team": {"name": "B"},
        }]
        result = Source(extractor).schedule("2026-12-20")
        assert result == [dict(id=1, kickoff=123, league="17", status="notstarted", home="A", away="B")]
        listing.assert_called_once_with(extractor, "2026-12-20", timezone_name="UTC",
                                        limit=5000, include_live=False, failed_tournaments=[])


    @patch("sofascore.upcoming._fetch_tournament_events", side_effect=NotFoundError())
    @patch("sofascore.upcoming._scheduled_entries")
    def test_tournament_failure_is_distinct_from_empty_calendar(self, entries, fetch):
        entries.return_value = [dict(region="europa", priority=80, unique_tournament_id=17)]
        source = Source(Mock(workers=1))
        source.extractor._filter_by_local_date.side_effect = lambda matches, *_: matches
        self.assertEqual(source.schedule("2026-12-22"), [])
        self.assertEqual(source.failed_tournaments, [17])
        fetch.side_effect = None
        fetch.return_value = []
        self.assertEqual(source.schedule("2026-12-22"), [])
        self.assertEqual(source.failed_tournaments, [])

    def test_analysis_requests_context(self):
        extractor = Mock()
        with patch("training.prospective_source.form.analyze_match") as analyze:
            Source(extractor).analysis(42)
        analyze.assert_called_once_with(extractor, 42, window=10, include_context=True,
                                        include_lineups=True, include_referee=True)


    def test_result_requires_confirmed_regulation_score(self):
        extractor = Mock()
        source = Source(extractor)
        extractor.get_match.return_value = {"match": {"status_type": "finished", "start_timestamp": 123, "regulation_score": [1, 2]}}
        assert source.result(42) == (123, [1, 2])
        extractor.get_match.return_value["match"].pop("regulation_score")
        assert source.result(42) is None
        extractor.get_match.return_value["match"].update(status_type="inprogress", regulation_score=[1, 2])
        assert source.result(42) is None


class FixtureVoidedTests(unittest.TestCase):
    def test_explicit_voids(self):
        extractor = Mock()
        for status, reason in (("canceled", "cancelled"), ("cancelled", "cancelled"), ("postponed", "postponed")):
            with self.subTest(status=status):
                extractor.get_match.return_value = {"match": {"status_type": status}}
                with self.assertRaises(FixtureVoided) as caught:
                    Source(extractor).result(42)
                self.assertEqual(caught.exception.reason, reason)
                self.assertIsInstance(caught.exception, ValueError)

    def test_ambiguous_statuses_are_pending(self):
        extractor = Mock()
        for status in (None, "delayed", "interrupted", "inprogress"):
            with self.subTest(status=status):
                extractor.get_match.return_value = {"match": {"status_type": status}}
                self.assertIsNone(Source(extractor).result(42))
