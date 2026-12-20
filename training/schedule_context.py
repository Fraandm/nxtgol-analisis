"""Resumen descriptivo del calendario anterior a una previa."""
from datetime import datetime, timezone


def _instant(value):
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, timezone.utc)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (ValueError, OSError, OverflowError):
        pass
    return None


def describe(analysis):
    match = analysis.get("match") or {}
    kickoff = _instant(match.get("start_timestamp"))
    missing = []
    result = {"source": analysis.get("source"), "generated_at": analysis.get("generated_at"),
              "competition": {"round": match.get("round"), "round_name": match.get("round_name")},
              "teams": {}, "missing": missing}
    if not kickoff:
        missing.append("kickoff")
    if match.get("round") is None and not match.get("round_name"):
        missing.append("competition.phase")
    standings = analysis.get("standings") or {}
    for side in ("home", "away"):
        block = (analysis.get("teams") or {}).get(side) or {}
        rows = block.get("matches")
        valid = []
        undated = 0
        if isinstance(rows, list) and kickoff:
            for row in rows:
                when = _instant(row.get("start_time"))
                if when is None:
                    undated += 1
                elif when.date() < kickoff.date():
                    valid.append((when, row))
        else:
            missing.append(f"{side}.history" if kickoff else f"{side}.kickoff")
        valid.sort(key=lambda pair: pair[0], reverse=True)
        recent = [(t, r) for t, r in valid if (kickoff - t).total_seconds() <= 14 * 86400] if kickoff else []
        visits_unknown = sum(type(r.get("home")) is not bool for _, r in recent)
        standing = standings.get(side)
        safe_standing = {k: v for k, v in (standing or {}).items() if k in
                         ("position", "matches", "wins", "draws", "losses", "points", "scores_for", "scores_against", "goal_difference", "points_per_game", "goal_difference_per_game") and isinstance(v, (int, float)) and not isinstance(v, bool)}
        if not safe_standing:
            missing.append(f"{side}.standings")
        if undated:
            missing.append(f"{side}.history_timestamps")
        if visits_unknown:
            missing.append(f"{side}.home_away")
        result["teams"][side] = {
            "rest_hours": round((kickoff - valid[0][0]).total_seconds() / 3600, 2) if valid else None,
            "matches_previous_14_days": len(recent) if isinstance(rows, list) and kickoff else None,
            "away_previous_14_days": sum(r.get("home") is False for _, r in recent) if isinstance(rows, list) and kickoff and not visits_unknown else None,
            "observed_prior_matches": len(valid) if isinstance(rows, list) and kickoff else None,
            "undated_matches": undated if isinstance(rows, list) and kickoff else None,
            "standings": safe_standing or None,
        }
        if not valid:
            missing.append(f"{side}.rest")
    if not result["source"]:
        missing.append("source")
    return result
