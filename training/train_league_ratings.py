"""Ajustar valoraciones solo en países de desarrollo y antes de 2026."""
import csv
import json
from collections import Counter
from datetime import date, datetime
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore.league_ratings import Ratings, probabilities
from training.collect_ratings import TRAIN, TEST, DATA
from training.train_experimental_strength import fit, target
from training.validate_engine_holdout import metrics

PARAMS = Path(__file__).with_name("ratings_coefficients.json")


def games(code, until):
    rows = []
    seen = set()
    with (DATA/(code+".csv")).open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            day = datetime.strptime(r["Date"],"%d/%m/%Y").date()
            if day >= until or (code=="SWZ" and r["League"].strip()!="Super League"):
                continue
            if not all(r[k].isdigit() for k in ("HG","AG")):
                continue
            key = day,r["Home"],r["Away"]
            if key in seen:
                raise ValueError(key)
            seen.add(key)
            rows.append(dict(day=day,season=r["Season"],home=[r["Home"],int(r["HG"])],
                             away=[r["Away"],int(r["AG"])]))
    return sorted(rows,key=lambda r:r["day"])


def replay(code, start, until):
    state = Ratings()
    for day, events in groupby(games(code,until),key=lambda g:g["day"]):
        events = list(events)
        names = {e[s][0] for e in events for s in ("home","away")}
        state.opening(events[0]["season"],day,names)
        if day >= start:
            for game in events:
                home,away = game["home"][0],game["away"][0]
                yield game, state.signals(home,away), min(len(state.form[t]) for t in (home,away))
        state.close(day,events)


def learn():
    assert not set(TEST)&set(TRAIN)
    rows = [(g["day"],x,target(g)) for c in TRAIN for g,x,n in
            replay(c,date(2015,1,1),date(2026,1,1)) if n>=5]
    train = np.array([d.year<=2022 for d,_,_ in rows])
    w,d = [np.array(b) for b in zip(*(x for _,x,_ in rows))]
    y = np.array([k for _,_,k in rows])
    design = np.zeros((len(rows),3,w.shape[1]+d.shape[1]))
    design[:,0,:6],design[:,2,:6] = w/2,-w/2
    design[:,1,6:] = d
    coeff = fit(np.zeros((train.sum(),3)),design[train],y[train],10)
    params = dict(win=coeff[:6].tolist(),draw=coeff[6:].tolist())
    p = probabilities(w[~train],d[~train],params)
    hits = p.argmax(1)==y[~train]
    # Umbral definido sin acceso a resultados de las seis ligas de prueba.
    checks = {}
    for t in (.50,.55,.60,.625,.65,2/3,.675,.70,.725,.75,.80):
        mask = p.max(1) >= t
        checks[t] = [int(mask.sum()),float(hits[mask].mean()) if mask.any() else None]
    threshold = next((t for t,(n,rate) in checks.items() if n>=150 and rate>=2/3),None)
    params.update(training=int(train.sum()),validation=int((~train).sum()),
                  validation_metrics=metrics(p,y[~train]).tolist(),threshold=threshold,checks=checks)
    print(params)
    PARAMS.write_text(json.dumps(params,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    learn()
