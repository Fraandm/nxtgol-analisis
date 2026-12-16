"""Tasas para ligas de clubes con estadísticas básicas, sin xG ni alineaciones."""

import numpy as np

from . import neural, normalize, regions


def features(analysis):
    match = analysis.get("match") or {}
    league = (match.get("tournament") or {}).get("id")
    if (not isinstance(league, int) or league <= 0 or league in neural.COMPETITION_IDS
            or league in regions.NATIONAL_TOURNAMENT_IDS
            or league in regions.FRIENDLY_TOURNAMENT_IDS
            or normalize.lineup_status(analysis.get("lineups")) in ("probable", "confirmada")):
        return None
    vectors = []
    for side in ("home", "away"):
        rows = analysis["teams"][side]["matches"][:10]
        if any(neural._number(r.get(key)) is not None for r in rows
               for key in ("xg_for", "xg_against")):
            return None
        keys = ("goals_for", "goals_against", "shots", "shots_against",
                "shots_on_target", "shots_on_target_against", "corners", "corners_against")
        data = [[neural._number(r.get(k)) for k in keys] for r in rows]
        valid = [
            row for row in data
            if all(v is not None and v >= 0 for v in row)
            and row[4] <= row[2] and row[5] <= row[3]
        ]
        table = (analysis.get("standings") or {}).get(side) or {}
        games = neural._number(table.get("matches"))
        ppg = neural._number(table.get("points_per_game"))
        gd = neural._number(table.get("goal_difference_per_game"))
        if len(valid) < 5 or not games or games < 5 or ppg is None or gd is None:
            return None
        shrink = games / (games + 8)
        vectors.append([*np.mean(valid, axis=0), (ppg-1.35)*shrink, gd*shrink])
    home, away = vectors
    return np.array([[1, 1, *home, *away], [1, 0, *away, *home]])


# training/train_basic_rates.py, temporadas 2023/24 y 2024/25.
# Columnas: goles, tiros a puerta sin gol y demás remates.
WEIGHTS = np.array([
    [-0.817304936, 0.16734011, 1.160351971],
    [0.244116873, 0.192191981, 0.204353003],
    [0.01292995, -0.042213749, -0.005058723],
    [0.002154282, -0.000110836, -0.009529076],
    [0.01025523, 0.018459067, 0.039560642],
    [-0.004271305, -0.010899953, -9.2195e-05],
    [0.051259356, 0.042121943, -0.023212227],
    [0.002821414, 0.034361826, -0.011973951],
    [0.033518853, 0.007206317, 0.000527535],
    [-0.012694942, 0.003555068, 0.005639895],
    [0.05767518, 0.049740059, 0.030539632],
    [0.177063527, 0.112262375, 0.074269054],
    [0.062896421, 0.025403806, -0.011443743],
    [-0.010997671, -0.064052859, 0.012933968],
    [-0.002627358, -0.008278564, -9.3959e-05],
    [0.023438733, 0.02033763, 0.043700872],
    [0.015824845, 0.020786349, 0.001452146],
    [0.010150058, 0.054479367, -0.022910316],
    [-0.003987684, -0.003705973, 0.001852299],
    [0.023029948, -0.005489012, 0.000821683],
    [-0.101541447, -0.006067284, -0.082305703],
    [-0.18556049, -0.155208069, -0.050935987],
])


def estimate(analysis):
    x = features(analysis)
    if x is None:
        return None
    return np.clip(np.exp(np.clip(x @ WEIGHTS, -4, 4)),
                   [0.15, 0.6, 2.0], [4.5, 9.0, 22.0])
