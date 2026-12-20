"""Rasgos prepartido de las alineaciones normalizadas de SofaScore."""

import math


_POSITIONS = {
    "G": "goalkeeper",
    "D": "defense",
    "M": "midfield",
    "F": "forward",
}
_LINES = (*_POSITIONS.values(), "unknown")


def _rows(side, key):
    rows = side.get(key)
    if not isinstance(rows, list):
        return None
    return [row if isinstance(row, dict) else {} for row in rows]


def _value(row):
    value = row.get("market_value")
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def _summary(rows):
    if rows is None:
        return dict(count=None, valued_count=None, market_value=None, top_value_share=None)
    values = [_value(row) for row in rows]
    known = [value for value in values if value is not None]
    total = sum(known) if len(known) == len(rows) else None
    return dict(
        count=len(rows), valued_count=len(known), market_value=total,
        top_value_share=max(known) / total if total else None,
    )


def _by_position(rows):
    groups = {line: [] for line in _LINES}
    for row in rows or ():
        code = row.get("position")
        line = _POSITIONS.get(code.strip().upper(), "unknown") if isinstance(code, str) else "unknown"
        groups[line].append(row)
    result = _summary(rows)
    result["by_position"] = {
        line: _summary(group if rows is not None else None) for line, group in groups.items()
    }
    return result


def _side(side):
    players = _rows(side, "players")
    missing = _rows(side, "missing_players")
    starters, substitutes = None, None
    unknown_role = None
    if players:
        starters = [row for row in players if row.get("substitute") is False]
        substitutes = [row for row in players if row.get("substitute") is True]
        unknown_role = len(players) - len(starters) - len(substitutes)
    elif not missing:
        # The normalizer emits two empty lists even when a side has no data.
        missing = None
    return dict(
        available=bool(starters),
        players_count=len(players) if players else None,
        unknown_role_count=unknown_role,
        starters=_by_position(starters),
        substitutes=_by_position(substitutes),
        missing=_by_position(missing),
    )


def describe(analysis):
    """Resume el campo normalizado `lineups` de una captura prepartido.

    Los valores agregados requieren cobertura completa de su grupo. Una lista
    de bajas vacía junto con jugadores disponibles se interpreta como cero
    bajas publicadas.
    """
    lineups = analysis.get("lineups") or {}
    sides = {name: _side(lineups.get(name) or {}) for name in ("home", "away")}
    available = any(side["available"] for side in sides.values())
    confirmed = lineups.get("confirmed")
    return dict(
        available=available,
        confirmed=confirmed if available and isinstance(confirmed, bool) else None,
        **sides,
    )
