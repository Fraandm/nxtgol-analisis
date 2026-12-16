"""Prueba retrospectiva en 2025/26, con las mismas estadísticas y semilla."""
import json
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

import numpy as np

from sofascore import simulation, basic_rates
from sofascore.calibration import calibration
from training.train_basic_rates import samples, CODES
from training.validate_weight import summary


def run(code):
    rows = []
    for i,(day, analysis, _, target) in enumerate(samples("2526",code)):
        seed = CODES.index(code)*10000 + i
        with patch.object(basic_rates, "estimate", return_value=None):
            baseline = simulation.run_simulation(analysis, 5000, seed)
        candidate = simulation.run_simulation(analysis, 5000, seed)
        assert candidate.model["neural"]["attack_model"] == "basic_poisson_v1"
        goals = target[:,0]
        winner = 1-int(np.sign(goals[0]-goals[1]))
        values = []
        for result in (baseline,candidate):
            x,y = (result.samples[s+"_goals"] for s in ("home","away"))
            p = np.array([(x>y).mean(), (x==y).mean(), (x<y).mean()])
            means = []
            for side in ("home","away"):
                b = result.model[side]
                mean = b["shots"]*b["shots_on_target_p"]
                means.append([mean*b["conversion"],mean,b["shots"]])
            actual = target.cumsum(axis=1)
            error = np.abs(actual-means).mean(axis=0)
            values.append([np.sum((p-np.eye(3)[winner])**2),-np.log(max(p[winner],1e-9)),
                           *error, (x+y==0).mean(), p[1], sum(t[0] for t in means), *p])
        rows.append((code,day,values,winner,int(goals.sum())))
    print(code,len(rows),flush=True)
    return rows


def main():
    with ProcessPoolExecutor(5) as pool:
        records = [r for group in pool.map(run,CODES) for r in group]
    y = [r[3] for r in records]
    outcomes = np.array([r[4] for r in records])
    pairs = [(c,d,[s[:-3] for s in values]) for c,d,values,_,_ in records]
    report = dict(metrics=["Brier","log_loss","MAE goals","MAE on target","MAE shots",
                           "P(0-0)","P(draw)","mean goals"],
                  overall=summary(pairs),observed_zero=float((outcomes==0).mean()),
                  observed_goals=float(outcomes.mean()),iterations=5000,
                  calibration=[calibration([r[2][i][-3:] for r in records],y) for i in (0,1)],
                  leagues={c:summary([r for r in pairs if r[0]==c]) for c in CODES})
    print(json.dumps(report["overall"]))
    from pathlib import Path
    Path(__file__).with_name("basic_rates_report.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__ == "__main__":
    main()
