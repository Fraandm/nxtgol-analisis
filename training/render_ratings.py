"""Genera un explorador sin red con las valoraciones al corte del informe."""
import csv
from datetime import date
from itertools import groupby
import json
from pathlib import Path

from sofascore.league_ratings import Ratings, probabilities
from training.train_league_ratings import games
from training.validate_league_ratings import frozen, OUT, STOP

NAMES = dict(CHN="China", FIN="Finlandia", IRL="Irlanda", POL="Polonia",
             ROU="Rumanía", SWZ="Suiza")


def snapshot(code, until, weights):
    state = Ratings()
    teams = set()
    season = None
    for day, batch in groupby(games(code,until),key=lambda g:g["day"]):
        rows = list(batch)
        if rows[0]["season"] != season:
            teams.clear()
            season = rows[0]["season"]
        names = {r[s][0] for r in rows for s in ("home","away")}
        teams.update(names)
        state.opening(season,day,names)
        state.close(day,rows)
    names = sorted(t for t in teams if len(state.form[t])>=5)
    predictions = [[probabilities(*state.signals(h,a),weights).round(7).tolist()
                    if h!=a else None for a in names] for h in names]
    return dict(name=NAMES[code],teams=names,p=predictions,day=day.isoformat(),season=season)


def render():
    weights = frozen()
    data = {code:snapshot(code,STOP,weights) for code in NAMES}
    with OUT.with_suffix(".csv").open(encoding="utf8") as f:
        rows = [r for r in csv.DictReader(f) if r["v212_h"]]
    for code, league in data.items():
        group = [r for r in rows if r["league"]==code]
        def hits(prefix):
            return sum(max(zip([float(r[prefix+k]) for k in "hda"],"1X2"),key=lambda t:t[0])[1]==r["actual"]
                       for r in group)
        league["n"],league["old"],league["new"] = len(group),hits("v212_"),hits("new_")
    template = Path(__file__).with_name("ratings_template.html").read_text(encoding="utf8")
    html = template.replace("/*DATA*/",json.dumps(data,ensure_ascii=False).replace("<",r"\u003c"))
    OUT.with_suffix(".html").write_text(html,encoding="utf8")


if __name__=="__main__":
    render()
