"""Fuerza dinámica por competición con tres ritmos de adaptación, sin cuotas."""
from collections import defaultdict
from datetime import date
import math

import numpy as np

# Actualización simultánea tras cerrar la jornada. Las tres columnas usan
# resultados, resultados recientes y margen de goles limitado, respectivamente.
class Ratings:
    def __init__(self):
        self.rating = defaultdict(lambda: np.zeros(3))
        self.last = {}
        self.form = defaultdict(list)
        self.league = np.array([48., 26., 130., 100.])  # local, empate, goles por lado, partidos
        self.season = None

    def opening(self, season, day, names):
        if self.season is not None and season != self.season:
            for value in self.rating.values():
                value *= [0.8, 0.45, 0.72]
        self.season = season
        for name in names:
            if name in self.last and (day-self.last[name]).days > 365:
                self.rating[name] *= .35
                self.form[name].clear()
            if not self.form[name] and len(self.last) >= 8:
                self.rating[name][:] = -.4

    def signals(self, home, away):
        def attack(team):
            form = self.form[team][-16:]
            return sum(form)/(len(form)+8)
        delta = self.rating[home] - self.rating[away]
        base = self.league[:3]/self.league[3]
        gap = (delta[0] + delta[2])/2
        # Simetría entre rivales, salvo el efecto de localía.
        win = [1., *delta, attack(home)-attack(away), (base[0]-.45)*8]
        draw = [1., abs(gap), (base[1]-.26)*10, (base[2]-1.3)*2]
        return np.array(win), np.array(draw)

    def close(self, day, games):
        changes = defaultdict(lambda: np.zeros(3))
        advantage = np.clip(2*(self.league[0]/self.league[3]-.25),.1,.7)
        for g in games:
            h,a = g["home"][0],g["away"][0]
            gd = g["home"][1]-g["away"][1]
            win = float(gd>0)
            draw = float(gd==0)
            predicted = 1/(1+np.exp(-(self.rating[h]-self.rating[a]+advantage)))
            actual = win+.5*draw
            step = (actual-predicted)*[.16,.44,.25]
            step[2] *= 1+.45*min(3,max(0,abs(gd)-1))
            changes[h] += step
            changes[a] -= step
            self.form[h].append(max(-3,min(3,gd)))
            self.form[a].append(max(-3,min(3,-gd)))
            self.last[h] = self.last[a] = day
            self.league *= .997
            self.league += [win,draw,(g["home"][1]+g["away"][1])/2,1]
        for name,delta in changes.items():
            self.rating[name] += delta


def probabilities(win, draw, weights):
    # La razón de victorias se estima aparte del nivel de empate.
    s = np.asarray(win) @ weights["win"]
    d = np.asarray(draw) @ weights["draw"]
    logits = np.stack((s/2,d,-s/2),axis=-1)
    values = np.exp(logits-logits.max(axis=-1,keepdims=True))
    return values / values.sum(axis=-1,keepdims=True)
