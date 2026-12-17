"""Valoración de selecciones absolutas. Las actualizaciones se hacen al cerrar el día."""

from collections import defaultdict
from datetime import date
import math

import numpy as np


class InternationalRatings:
    """Elo con varias velocidades, margen limitado y decaimiento por inactividad."""

    def __init__(self):
        self.scores = defaultdict(lambda: np.zeros(5))
        self.last = {}
        self.n = defaultdict(int)

    def rating(self, team, day):
        if team not in self.last:
            return np.zeros(5)
        age = (day - self.last[team]).days
        if age < 0:
            raise ValueError("Se intentó usar información posterior al partido.")
        return self.scores[team] * math.exp(-max(0, age - 180) / 2400)

    def features(self, home, away, day, neutral):
        h, a = self.rating(home, day), self.rating(away, day)
        return design(h, a, neutral)

    def finish_day(self, day, events):
        steps = defaultdict(lambda: np.zeros(5))
        for event in events:
            h, a, hg, ag, neutral = event
            advantage = 0 if neutral else 0.48
            gap = self.rating(h, day) - self.rating(a, day) + advantage
            expected = 1 / (1 + np.exp(-gap))
            result = (1 + np.sign(hg - ag)) / 2
            margin = min(abs(hg - ag), 5)
            adj = min(max(margin - 1, 0), 3)
            change = (result - expected) * np.array([0.13, 0.34, 0.2, 0.47, 0.0])
            change[2:4] *= 1 + 0.42 * adj
            # Diferencia de goles suavizada frente a la esperable con este rival.
            change[4] = 0.17 * (
                np.sign(hg - ag) * math.sqrt(margin) - 1.8 * math.tanh(gap[4] / 2)
            )
            steps[h] += change
            steps[a] -= change
            self.n[h] += 1
            self.n[a] += 1
        for name, delta in steps.items():
            self.scores[name] = self.rating(name, day) + delta
            self.last[name] = day


def design(home, away, neutral):
    delta = np.asarray(home) - np.asarray(away)
    edge = 0.0 if neutral else 1.0
    distance = abs(delta[2] + 0.48 * edge)
    # Intercambiar equipos en campo neutral invierte las dos victorias.
    win = [edge, *delta, np.tanh(delta[2]), delta[2] * edge]
    draw = [1.0, edge, distance, np.tanh(distance), min(2.0, abs(home[2] + away[2]))]
    matrix = np.zeros((3, len(win) + len(draw)))
    matrix[0, : len(win)] = win
    matrix[2, : len(win)] = -matrix[0, : len(win)]
    matrix[1, len(win) :] = draw
    return matrix


def predict(x, coefficients):
    scores = x @ np.asarray(coefficients)
    weights = np.exp(scores - scores.max(axis=-1, keepdims=True))
    return weights / weights.sum(axis=-1, keepdims=True)


from datetime import datetime, timezone
from functools import lru_cache
import json
from pathlib import Path

from .regions import NATIONAL_TOURNAMENT_IDS, FRIENDLY_TOURNAMENT_IDS

MODEL = Path(__file__).with_name("models") / "experimental_national.json"


@lru_cache(maxsize=1)
def snapshot():
    return json.loads(MODEL.read_bytes())


def scenarios(match):
    """Dos sedes posibles. No se presupone que el primer equipo sea anfitrión."""
    tournament = (match.get("tournament") or {}).get("id")
    if (
        match.get("status_type") != "notstarted"
        or tournament not in NATIONAL_TOURNAMENT_IDS - FRIENDLY_TOURNAMENT_IDS
    ):
        return None
    try:
        day = datetime.fromtimestamp(match["start_timestamp"], timezone.utc).date()
        data = snapshot()
        age = (day - date.fromisoformat(data["through"])).days
        if not 0 < age <= 180:
            return None
        state = InternationalRatings()
        for side in ("home", "away"):
            entry = data["teams"][str((match.get(side + "_team") or {}).get("id"))]
            state.last[side] = date.fromisoformat(entry["last"])
            state.scores[side] = np.asarray(entry["scores"])

        def estimate(neutral):
            p = predict(
                state.features("home", "away", day, neutral), data["coefficients"]
            )
            return dict(zip(("home", "draw", "away"), p.tolist()))

        return dict(
            through=data["through"], home=estimate(False), neutral=estimate(True)
        )
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        return None
