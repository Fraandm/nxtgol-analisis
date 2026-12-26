"""Extrae contrastes numéricos de una captura prepartido."""

import math
from operator import sub

from training.lineup_context import _LINES


_SIDES = ("home", "away")
_SCHEDULE_FIELDS = ("rest_hours", "matches_previous_14_days", "away_previous_14_days")


def _number(value):
    if type(value) in (int, float) and 0 <= value and math.isfinite(value):
        return float(value)
    return None


def _value(summary, expected_count=None):
    count = summary.get("count")
    if type(count) is not int or count < 0 or count != summary.get("valued_count"):
        return None
    if expected_count is not None and count != expected_count:
        return None
    value = _number(summary.get("market_value"))
    return value if count or value == 0 else None


def _position_value(summary, position):
    return _value((summary.get("by_position") or {}).get(position) or {})


def _contrast(home, away):
    scale = max(home, away)
    if not scale:
        return 0.0
    home, away = home / scale, away / scale
    return (home - away) / (home + away)


def _weight(missing, starters):
    scale = max(missing, starters)
    if not scale:
        return 0.0
    missing, starters = missing / scale, starters / scale
    return missing / (missing + starters)


def _record(result, name, pair, combine=_contrast):
    available = all(value is not None for value in pair)
    result[name] = combine(*pair) if available else 0.0
    result[f"{name}_available"] = float(available)


def _lineup(result, lineup):
    starters = [(lineup.get(side) or {}).get("starters") or {} for side in _SIDES]
    missing = [(lineup.get(side) or {}).get("missing") or {} for side in _SIDES]
    totals = [_value(summary, 11) for summary in starters]
    confirmed = lineup.get("confirmed") is True and all(total is not None for total in totals)
    missing_complete = confirmed and all(_value(summary) is not None for summary in missing)

    for position in (None, *_LINES):
        suffix = f"_{position}" if position else ""
        values = totals if position is None else [_position_value(summary, position) for summary in starters]
        missing_values = [
            _value(summary) if position is None else _position_value(summary, position)
            for summary in missing
        ]
        weights = [
            _weight(value, total) if missing_complete and value is not None else None
            for value, total in zip(missing_values, totals)
        ]
        _record(result, f"starters_value{suffix}", values if confirmed else (None, None))
        _record(result, f"missing_weight{suffix}", weights, sub)


def _complete_history(history):
    rest = _number(history.get("rest_hours"))
    recent = history.get("matches_previous_14_days")
    away = history.get("away_previous_14_days")
    observed = history.get("observed_prior_matches")
    undated = history.get("undated_matches")
    return (
        rest is not None
        and all(type(count) is int for count in (recent, away, observed, undated))
        and observed > 0 and undated == 0 and 0 <= away <= recent <= observed
    )


def features(payload):
    """Devuelve contrastes local-visitante e indicadores de cobertura en orden fijo."""
    result = {}
    _lineup(result, payload.get("lineup") or {})
    teams = (payload.get("schedule") or {}).get("teams") or {}
    histories = [teams.get(side) or {} for side in _SIDES]
    complete = all(_complete_history(history) for history in histories)
    for field in _SCHEDULE_FIELDS:
        values = [history[field] for history in histories] if complete else (None, None)
        _record(result, field, values)
    return result
