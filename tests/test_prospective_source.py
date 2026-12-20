import unittest
from unittest.mock import Mock, patch

from training.prospective_source import Source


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
        listing.assert_called_once_with(extractor, "2026-12-20", timezone_name="UTC", limit=5000, include_live=False)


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
