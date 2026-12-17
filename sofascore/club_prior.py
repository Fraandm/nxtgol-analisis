"""Valoración previa al día de partido, sin consultar el mercado actual."""

from collections import defaultdict
from pathlib import Path
import math, json
from functools import lru_cache
import numpy as np

MODEL = Path(__file__).with_name("models") / "club_prior_20261217.json"


class State:
    def __init__(self):
        self.teams = {}
        self.last = {}
        self.n = defaultdict(int)
        self.level = np.array([0.43, 0.26, 2.6, 0.0])
        self.season = None

    def open(self, season, day, names):
        if self.season is not None and season != self.season:
            for v in self.teams.values():
                v *= np.array([0.8, 0.45, 0.75, 0.89, 0.75, 0.87])
        self.season = season
        for t in names:
            if t not in self.teams or (
                t in self.last and (day - self.last[t]).days > 365
            ):
                init = -0.52 if self.last else 0
                self.teams[t] = np.array([init, init, init, init, init, 0.0])
                self.n[t] = 0

    def close(self, day, games):
        steps = defaultdict(lambda: np.zeros(6))
        stats = []
        for g in games:
            h, a = g["home"], g["away"]
            gd = g["hg"] - g["ag"]
            diff = self.teams[h] - self.teams[a]
            outcome = (1 + np.sign(gd)) / 2
            expected = 1 / (1 + np.exp(-(diff[:3] + self.level[0]) * 0.75))
            delta = (outcome - expected) * [0.26, 0.59, 0.27]
            delta[2] *= 1 + 0.44 * min(3, max(0, abs(gd) - 1))
            steps[h][:3] += delta
            steps[a][:3] -= delta
            if g["price"] is not None:
                gap, goals = g["price"]
                residual = np.clip(gap - diff[3:5] - self.level[0], -2.5, 2.5)
                correction = residual * np.array([0.19, 0.38])
                steps[h][3:5] += correction
                steps[a][3:5] -= correction
                pace = 0.24 * (
                    goals - self.level[3] - self.teams[h][5] - self.teams[a][5]
                )
                steps[h][5] += pace
                steps[a][5] += pace
            else:
                gap, goals = self.level[0], self.level[3]
                steps[h][3:5] += delta[2]
                steps[a][3:5] -= delta[2]
            stats.append([gap, float(gd == 0), g["hg"] + g["ag"], goals])
            self.n[h] += 1
            self.n[a] += 1
        for t, step in steps.items():
            self.teams[t] += step
            self.last[t] = day
        self.level += (1 - 0.994 ** len(games)) * (np.mean(stats, 0) - self.level)


def features(h, a, level, use_price=True):
    delta = np.asarray(h) - a
    base = list(delta[:3])
    home, draw, goals, tempo = level
    gap = delta[2] + 0.45
    win = [1, *base, math.tanh(gap)]
    tie = [1, abs(gap), math.tanh(abs(gap)), (draw - 0.26) * 10, goals - 2.6]
    if use_price:
        edge = delta[4] + home
        win.extend([delta[3], delta[4], math.tanh(edge), home, edge * abs(edge)])
        tie.extend(
            [abs(edge), math.tanh(abs(edge)), abs(delta[3] + home), h[5] + a[5] + tempo]
        )
    matrix = np.zeros((3, len(win) + len(tie)))
    matrix[0, : len(win)] = win
    matrix[2] = -matrix[0]
    matrix[1, len(win) :] = tie
    return matrix


def predict(x, coef):
    z = x @ np.asarray(coef)
    p = np.exp(z - z.max(axis=-1, keepdims=True))
    return p / p.sum(axis=-1, keepdims=True)
