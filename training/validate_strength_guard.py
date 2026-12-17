"""Evaluación pareada. No elegir pesos ni umbrales sobre este conjunto."""
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

from sofascore import simulation, experimental_strength as candidate
from sofascore.calibration import calibration
from training.collect_strength_guard import DATA, END, LEAGUES, TEST_START, ROOT
from training.train_experimental_strength import read_games, evidence, target, PARAMS
from training.validate_engine_holdout import release, metrics, REF, METRICS

PREFIX = Path(__file__).with_name("strength_guard_20261216")
WEIGHTS_SHA = "da03140f9e839a0d8d255b45a45337271cc07321f06fc8f8dda798c42873dd96"
LABELS = ["v212", "integrated", "recalibrated"]


def summary(p, y):
    correct = p.argmax(1)==y
    confident = p.max(1)>=.7
    return dict(zip(METRICS,metrics(p,y).tolist()),correct=int(correct.sum()),
                picks=np.bincount(p.argmax(1),minlength=3).tolist(),
                high_confidence=dict(matches=int(confident.sum()),correct=int(correct[confident].sum())),
                calibration=calibration(p,y))


def intervals(p, y, days):
    # Se conserva la jornada entera para todas las ligas y los tres motores.
    groups = [np.where(days==day)[0] for day in sorted(set(days))]
    rng = np.random.default_rng(20261216)
    result = []
    for group in rng.integers(0,len(groups),size=(5000,len(groups))):
        ix = np.concatenate([groups[j] for j in group])
        new = metrics(p[ix,2],y[ix])
        result.append([*new, *(new-metrics(p[ix,0],y[ix])), *(new-metrics(p[ix,1],y[ix]))])
    bounds = np.quantile(result,[.025,.975],axis=0).T.tolist()
    return {k:dict(zip(METRICS,bounds[4*i:4*i+4])) for i,k in enumerate(
        ("recalibrated","delta_v212","delta_integrated"))}


def audit(ids):
    with Path("training/engine_pairs_20261216.csv").open() as f:
        previous = {r["espn_event"] for r in csv.DictReader(f)}
    previous.update(r["id"] for path in (ROOT/"backups/recalibration_161226").glob("2026*.json")
                    for r in json.loads(path.read_bytes()))
    from training.validate_calibration import EVENTS
    assert not (set(ids) & (previous | set(EVENTS)))
    assert len(set(ids))==len(ids)


def main():
    assert hashlib.sha256(PARAMS.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==WEIGHTS_SHA
    params = json.loads(PARAMS.read_bytes())
    assert params["features"]==list(candidate.FEATURES)
    assert not set(params["leagues"]) & LEAGUES and params["train_end"] < TEST_START
    old = release()
    skipped = Counter()
    cases = list(evidence(read_games(), LEAGUES, TEST_START, END.isoformat(), skipped))
    audit([g["id"] for g,d in cases])
    records = []
    for g,d in cases:
        original = old.run_simulation(d,10000,42)
        model = simulation.build_model(d)
        assert original.model==model
        joint = candidate.gd.joint_scores(model,1)
        assert candidate.design(d,model,joint) is not None
        new = candidate.adjusted_scores(d,model,joint,params["weights"])
        probabilities = [original.summary()["probabilities"]["winner"]]
        for j in (joint,new):
            probabilities.append(candidate.gd.markets(j,dict(home=0,away=0),[])["winner"])
        route=model["neural"].get("attack_model","full")
        records.append([g["id"],g["date"][:10],g["league"],route,target(g)] +
                       [w[k] for w in probabilities for k in ("home","draw","away")])
    p = np.array([r[5:] for r in records]).reshape(-1,3,3)
    assert np.allclose(p.sum(2),1,atol=.0002)
    p /= p.sum(2,keepdims=True)
    y = np.array([r[4] for r in records])
    days = np.array([r[1] for r in records])
    routes = np.array([r[3] for r in records])
    hit = p.argmax(2)==y[:,None]
    result = dict(commit=REF, iterations=10000, seed=42, numpy=np.__version__, params_sha256=WEIGHTS_SHA,
                  input_sha256=hashlib.sha256(b"".join(f.read_bytes() for f in sorted(DATA.glob("2026*.json")))).hexdigest(),
                  start=str(min(days)),end=str(max(days)),matches=len(y),days=len(set(days)),skipped=skipped,
                  leagues=Counter(r[2] for r in records),outcomes=np.bincount(y,minlength=3).tolist(),
                  wins=int((hit[:,2] & ~hit[:,0]).sum()),losses=int((~hit[:,2] & hit[:,0]).sum()),
                  ci95=intervals(p,y,days))
    for label in ["all",*sorted(set(routes))]:
        mask = np.ones(len(y),bool) if label=="all" else routes==label
        result[label] = {name:summary(p[mask,i],y[mask]) for i,name in enumerate(LABELS)}
        for name,values in result[label].items():
            print(label,name,{k:v for k,v in values.items() if k!="calibration"},
                  "draw",values["calibration"]["draw"]["predicted"],values["calibration"]["draw"]["observed"])
    print(result["ci95"])
    PREFIX.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    with PREFIX.with_suffix(".csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f)
        writer.writerow(["espn_id","day_utc","league","route","actual"]+
                        [f"{name}_{k}" for name in LABELS for k in ("home","draw","away")])
        for r in records:
            writer.writerow([*r[:4],"1X2"[r[4]],*r[5:]])


if __name__ == "__main__":
    main()
