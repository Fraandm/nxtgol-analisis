"""Reserva geográfica 2026. Historial de resultados, sin cuotas ni xG."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore.league_ratings import probabilities
from training.train_league_ratings import PARAMS, games, replay, target
from training.collect_ratings import DATA, TEST, TRAIN
from training.validate_engine_holdout import release, SIDES, metrics
from training.validate_strength_guard import summary
from training.train_neural import _table_context

OUT = Path(__file__).with_name("ratings_holdout_20261216")
START, STOP = date(2026,1,1),date(2026,12,17)


def frozen():
    raw = PARAMS.read_bytes().replace(b"\r\n",b"\n")
    assert hashlib.sha256(raw).hexdigest()=="6e4c784f930accb245ea059372806634fff5b60c54f512e8a1288b5097f50c28"
    return json.loads(raw)


def run(code):
    params = frozen()
    old = release()
    forecast = {}
    for game,x,n in replay(code,START,STOP):
        key = game["day"],game["home"][0],game["away"][0]
        forecast[key] = probabilities(*x,params),n
    history,table = defaultdict(list),defaultdict(Counter)
    ids = {}
    season = None
    rows = []
    for day,batch in groupby(games(code,STOP),key=lambda g:g["day"]):
        batch = list(batch)
        if season != batch[0]["season"]:
            table.clear()
            season = batch[0]["season"]
        for game in batch:
            if day < START:
                continue
            home,away = game["home"][0],game["away"][0]
            prob,n = forecast[day,home,away]
            y = target(game)
            base = [None]*3
            if n>=5:
                match = dict(tournament={"id":999999},start_timestamp=(day-date(1970,1,1)).days*86400)
                data = dict(match=match,standings={},teams={},use_neural=True)
                for s,name in zip(SIDES,(home,away)):
                    match[s+"_team"] = dict(id=ids.setdefault(name,-len(ids)-1),name=name)
                    prior = history[name][:10]
                    assert len(prior)>=5 and prior[0]["date"]<day.isoformat()
                    data["teams"][s] = dict(name=name,matches=prior)
                    standing = _table_context(table,name)
                    standing["matches"] = standing["matches_played"]
                    data["standings"][s] = standing
                sim = old.run_simulation(data,10000,42)
                x,z = sim.samples["home_goals"],sim.samples["away_goals"]
                base = [(x>z).mean(),(x==z).mean(),(x<z).mean()]
            rows.append([code,day.isoformat(),home,away,n,y,*base,*prob.tolist()])
        for game in batch:
            for side,rival in (("home","away"),("away","home")):
                team,own = game[side]
                other = game[rival][1]
                table[team].update(matches=1,goals_for=own,goals_against=other,
                                   points=3 if own>other else int(own==other))
                history[team].insert(0,dict(home=side=="home",date=day.isoformat(),
                                             start_time=day.isoformat()+"T00:00:00+00:00",
                                             goals_for=own,goals_against=other,stats_available=False))
    return rows


def evaluate(rows):
    p = np.array([r[-6:] for r in rows],dtype=float).reshape(-1,2,3)
    y = np.array([r[5] for r in rows])
    hit = p.argmax(2)==y[:,None]
    blocks = defaultdict(list)
    for i,r in enumerate(rows):
        blocks[r[0],date.fromisoformat(r[1]).isocalendar()[:2]].append(i)
    groups = list(blocks.values())
    rng = np.random.default_rng(16122026)
    delta = []
    for indices in rng.integers(0,len(groups),size=(3000,len(groups))):
        s = np.concatenate([groups[i] for i in indices])
        a,b = [metrics(p[s,i],y[s]) for i in range(2)]
        delta.append([b[0],*(b-a)])
    return dict(matches=len(rows),actual=np.bincount(y,minlength=3).tolist(),
                v212=summary(p[:,0],y),ratings=summary(p[:,1],y),blocks=len(groups),
                limits95=dict(zip(("accuracy","d_accuracy","d_brier","d_logloss","d_macro_ece"),
                                  np.quantile(delta,[.025,.975],axis=0).T.tolist())),
                wins=int((hit[:,1]&~hit[:,0]).sum()),losses=int((hit[:,0]&~hit[:,1]).sum()))


def main():
    params = frozen()
    assert set(TEST).isdisjoint(TRAIN)
    with ProcessPoolExecutor(4) as pool:
        rows = [r for group in pool.map(run,TEST) for r in group]
    eligible = [r for r in rows if r[4]>=5]
    selected = [r for r in eligible if max(r[-3:])>=params["threshold"]]
    report = dict(total=len(rows),threshold=params["threshold"],
                  all_ratings=summary(np.array([r[-3:] for r in rows]),np.array([r[5] for r in rows])),
                  eligible=evaluate(eligible),selected=evaluate(selected),
                  hashes={c:hashlib.sha256((DATA/(c+".csv")).read_bytes()).hexdigest() for c in TRAIN+TEST})
    with OUT.with_suffix(".csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f)
        writer.writerow(["league","date","home","away","prior_min","actual","v212_h","v212_d","v212_a","new_h","new_d","new_a"])
        for r in rows:
            writer.writerow([*r[:5],"1X2"[r[5]],*r[6:]])
    OUT.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    for key in ("eligible","selected"):
        v=report[key]
        print(key,v["matches"],v["actual"],v["limits95"])
        for label in ("v212","ratings"):
            print(label,{k:x for k,x in v[label].items() if k!="calibration"})


if __name__=="__main__":
    main()
