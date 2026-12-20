"""Recent results adjusted for opponent strength and home advantage."""

import math
from datetime import date, datetime, timezone


def match_day(value):
    """Convert a match date or Unix timestamp to a UTC date ordinal."""
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc).date().toordinal()
        return date.fromisoformat(str(value)[:10]).toordinal()
    except (ValueError, OSError, OverflowError):
        return 0


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def relative_strength(rows, today, ratings, team_rating, *, target_home=None):
    """Return the recency-weighted Elo score residual, shrunk toward zero.

    Ratings must be available before the target match. Only results from earlier
    days enter the last-ten window. The prior has the weight of four fresh
    results, and observed results lose half their weight every 30 days.
    With a target venue, emphasize comparable games and bounded goal margin.
    """
    if not _finite_number(team_rating):
        return 0.0

    history = []
    for row in rows:
        played = match_day(row.get("date"))
        scored = row.get("goals_for")
        conceded = row.get("goals_against")
        if 0 < played < today and all(_finite_number(goals) and goals >= 0
                                      for goals in (scored, conceded)):
            history.append((played, row))

    residual = 0.0
    weight_sum = 4.0
    for played, row in sorted(history, key=lambda item: item[0], reverse=True)[:10]:
        opponent = ratings.get(row.get("opponent"))
        if not _finite_number(opponent):
            continue
        home = row.get("home")
        if home is True or home is False:
            advantage = 55 if home else -55
        else:
            advantage = {"casa": 55, "fuera": -55}.get(row.get("venue"), 0)

        difference = team_rating - opponent + advantage
        exponent = max(-12.0, min(12.0, -difference / 400))
        expectation = 1 / (1 + 10 ** exponent)
        scored, conceded = row["goals_for"], row["goals_against"]
        observed = 1.0 if scored > conceded else 0.0 if scored < conceded else 0.5
        weight = 0.5 ** ((today - played) / 30)
        if target_home is not None:
            if advantage and (advantage > 0) == target_home:
                weight *= 2
            margin = max(-3, min(3, scored - conceded))
            observed = (observed + .5 + margin / 6) / 2
        residual += weight * (observed - expectation)
        weight_sum += weight
    return residual / weight_sum
