"""Fuerza relativa experimental para una liga sin Elo histórico."""

from collections import defaultdict
from itertools import groupby

import numpy as np


def strength(games):
    """Elo por competición con localía y margen acotado. Guardar antes de actualizar."""
    ratings = defaultdict(float)
    gaps = {}
    ordered = sorted(games, key=lambda pair: pair[0])
    for day, group in groupby(ordered, key=lambda pair: pair[0]):
        changes = defaultdict(float)
        for _, row in group:
            h, a = row["HomeTeam"], row["AwayTeam"]
            gap = ratings[h] - ratings[a]
            if h == a or (day, h, a) in gaps:
                raise ValueError("Partido inválido o duplicado")
            gaps[day, h, a] = gap / 100
            expected = 1 / (1 + 10 ** (-(gap + 55) / 400))
            margin = int(row["FTHG"]) - int(row["FTAG"])
            outcome = (1 + np.sign(margin)) / 2
            step = 24 * (outcome - expected) * (1 + 0.25 * min(2, max(0, abs(margin)-1)))
            changes[h] += step
            changes[a] -= step
        for team, change in changes.items():
            ratings[team] += change
    return gaps
