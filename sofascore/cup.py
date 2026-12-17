"""Estimación de copa a 90 minutos, con división deducida de jornadas anteriores."""

from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from .experimental_strength import _difference, predict

TIERS = (
    "Premier League",
    "Championship",
    "League One",
    "League Two",
    "National League",
)
CUPS = ("FA Cup", "EFL Cup")
PARAMS = Path(__file__).with_name("models") / "cup_20261217.json"


def side_features(rows, start):
    season = start.year - int(start.month < 7)
    recent = []
    for r in rows[:10]:
        if r.get("tournament") not in TIERS:
            continue
        try:
            day = datetime.fromisoformat(r["date"][:10]).date()
        except (TypeError, ValueError, KeyError):
            continue
        if (season, 7, 1) <= (day.year, day.month, day.day) and day < start.date():
            recent.append(r)
    tiers = {TIERS.index(r["tournament"]) for r in recent}
    if len(recent) < 2 or len(tiers) != 1:
        return None
    tier = tiers.pop()
    return tier, np.array(
        [
            _difference(recent, "goals_for", "goals_against"),
            _difference(recent, "shots", "shots_against") / 5,
            _difference(recent, "shots_on_target", "shots_on_target_against") / 2,
        ]
    )


def features(data):
    match = data.get("match") or {}
    t = match.get("tournament") or {}
    if (
        t.get("category") != "England"
        or t.get("name") not in CUPS
        or match.get("status_type") != "notstarted"
        or data.get("actual")
    ):
        return None
    try:
        start = datetime.fromtimestamp(match["start_timestamp"], timezone.utc)
    except (OSError, OverflowError, KeyError, TypeError, ValueError):
        return None
    pair = [
        side_features(
            ((data.get("teams") or {}).get(s) or {}).get("matches") or [], start
        )
        for s in ("home", "away")
    ]
    if None in pair:
        return None
    (h, a), (v, b) = pair
    gap = v - h
    cup = float(t["name"] == "EFL Cup")
    win = np.array([1, cup, gap, int(v > 0) - int(h > 0), gap * cup, *(a - b), 0, 0, 0])
    draw = np.zeros_like(win)
    draw[-3:] = [1, cup, abs(gap)]
    return np.stack((win / 2, draw, -win / 2)), h, v


def forecast(data):
    import json

    features_result = features(data)
    if features_result is None or data["match"]["start_timestamp"] < 1704067200:
        return None
    x, h, v = features_result
    p = predict(0, x, json.loads(PARAMS.read_bytes())["weights"])
    return dict(
        winner=dict(zip(("home", "draw", "away"), p.tolist())),
        cup_tiers=[TIERS[h], TIERS[v]],
    )
