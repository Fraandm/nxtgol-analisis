"""Fuente prospectiva SofaScore, sin dependencia de la interfaz ni historial."""

import argparse
import json
from datetime import date

from sofascore import form, upcoming
from sofascore.client import ClientConfig, SofaScoreClient
from sofascore.extractor import SofaScoreExtractor


class FixtureVoided(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class Source:
    def __init__(self, extractor=None):
        self.extractor = extractor or SofaScoreExtractor(
            SofaScoreClient(ClientConfig(use_cache=False, timeout=15, retries=1))
        )

    def schedule(self, day):
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError("La fecha debe ser YYYY-MM-DD")
        self.failed_tournaments = []
        matches = upcoming.list_upcoming(self.extractor, day, timezone_name="UTC",
                                         limit=5000, include_live=False,
                                         failed_tournaments=self.failed_tournaments)
        rows = []
        for match in matches:
            tournament = match.get("tournament") or {}
            home, away = match.get("home_team") or {}, match.get("away_team") or {}
            if not all((match.get("id"), match.get("start_timestamp"), tournament.get("id"), home.get("name"), away.get("name"))):
                continue
            rows.append(dict(id=match["id"], kickoff=match["start_timestamp"],
                             league=str(tournament["id"]), status=match.get("status_type"),
                             home=home["name"], away=away["name"]))
        return rows

    def analysis(self, match_id):
        return form.analyze_match(self.extractor, int(match_id), window=10,
                                 include_context=True, include_lineups=True,
                                 include_referee=True)

    def confirmed(self, match_id):
        detail = self.extractor.get_match(int(match_id), sections=["lineups"])
        return (detail.get("lineups") or {}).get("confirmed") is True

    def result(self, match_id):
        match = self.extractor.get_match(int(match_id)).get("match") or {}
        status = match.get("status_type")
        if status in ("canceled", "cancelled", "postponed"):
            raise FixtureVoided("cancelled" if status in ("canceled", "cancelled") else "postponed")
        score = match.get("regulation_score")
        if score is None and match.get("status_code") == 100:
            score = [match.get("home_score"), match.get("away_score")]
        kickoff = match.get("start_timestamp")
        if (match.get("status_type") != "finished" or not kickoff
                or not isinstance(score, (list, tuple)) or len(score) != 2
                or not all(type(n) is int and n >= 0 for n in score)):
            return None
        return kickoff, list(score)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", help="Fecha UTC YYYY-MM-DD")
    args = parser.parse_args()
    print(json.dumps(Source().schedule(args.day), indent=2))


if __name__ == "__main__":
    main()
