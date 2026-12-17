"""Entrena y congela la recalibración con ligas separadas de la reserva externa."""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from itertools import groupby

import numpy as np

from sofascore import experimental_strength as candidate, simulation
from training.collect_strength_guard import DATA, DEV, LEAGUES, NATIVE, START, END, TRAIN_END
from training.validate_engine_holdout import incorporate, SIDES, metrics
from training.train_neural import _table_context

PARAMS = candidate.PARAMS


def read_games():
    paths = sorted(DATA.glob("2026*.json"))
    assert len(paths) == (END-START).days+2
    games = {}
    for path in paths:
        for event in json.loads(path.read_bytes()):
            if games.setdefault(event["id"], event) != event:
                raise ValueError("Evento contradictorio")
    assert not (DEV & LEAGUES)
    return sorted(games.values(),key=lambda g:(g["league"],g["date"],g["id"]))


def evidence(games, leagues, first, last, skipped):
    for code, group in groupby(games, key=lambda g:g["league"]):
        if code not in leagues:
            continue
        history, table = defaultdict(list), defaultdict(Counter)
        for day, day_rows in groupby(group, key=lambda g:g["date"][:10]):
            if day > last:
                break
            batch = list(day_rows)
            if day >= first:
                for game in batch:
                    ids = {side:game[side][0] for side in SIDES}
                    if min(len(history[t]) for t in ids.values()) < 5:
                        skipped[code] += 1
                        continue
                    timestamp = datetime.fromisoformat(game["date"].replace("Z","+00:00")).timestamp()
                    match = dict(tournament=dict(id=NATIVE.get(code,999999)), start_timestamp=timestamp)
                    data = dict(teams={},match=match,standings={},use_neural=True)
                    for side, team in ids.items():
                        prior = history[team][:10]
                        assert all(r["date"] < day for r in prior)
                        match[side+"_team"] = dict(name=team,id=-int(team))
                        data["teams"][side] = dict(matches=prior,name=team)
                        standing = _table_context(table,team)
                        standing["matches"] = standing["matches_played"]
                        data["standings"][side] = standing
                    yield game, data
            for game in batch:
                incorporate(game,history,table)


def target(game):
    return 1-int(np.sign(game["home"][1]-game["away"][1]))


def fit(logp, x, y, penalty):
    # Cero corresponde al motor sin recalibración. Newton con penalización L2.
    weights = np.zeros(x.shape[-1])
    for _ in range(60):
        p = candidate.predict(logp,x,weights)
        centered = x - (p[:,:,None]*x).sum(axis=1,keepdims=True)
        grad = np.einsum("ij,ijk->k",p-np.eye(3)[y],x) + penalty*weights
        hess = np.einsum("ij,ijk,ijl->kl",p,centered,centered) + penalty*np.eye(len(weights))
        delta = np.linalg.solve(hess,grad)
        weights -= delta
        if abs(delta).max()<1e-9:
            return weights
    raise ValueError("Sin convergencia")


def train():
    days, labels, offsets, features, ids = [], [], [], [], []
    games = read_games()
    for game,data in evidence(games,DEV,"2026-08-01",TRAIN_END,Counter()):
        m = simulation.build_model(data)
        logp,x = candidate.design(data,m,candidate.gd.joint_scores(m,1))
        days.append(game["date"][:10])
        labels.append(target(game))
        offsets.append(logp)
        features.append(x)
        ids.append(game["id"])
    logp,x,y = map(np.array,(offsets,features,labels))
    train_mask = np.array([d<"2026-10-01" for d in days])
    validation = ~train_mask
    scores = {}
    for penalty in (2, 10, 50, 250):
        weights = fit(logp[train_mask],x[train_mask],y[train_mask],penalty)
        probs = candidate.predict(logp[validation],x[validation],weights)
        scores[penalty] = metrics(probs,y[validation]).tolist()
    penalty = min(scores,key=lambda k:scores[k][2])
    weights = fit(logp,x,y,penalty)
    report = dict(features=candidate.FEATURES, weights=weights.tolist(),penalty=penalty,
                  train_start=min(days),train_end=max(days), matches=len(y),
                  selection_matches=int(validation.sum()),validation_metrics=scores,
                  leagues=sorted(DEV), train_ids_sha256=hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
                  score_columns=["accuracy","brier","logloss","macro_ece"])
    print(report)
    PARAMS.write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    train()
