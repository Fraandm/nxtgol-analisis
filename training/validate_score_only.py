"""Reserva para sesiones de clubes donde solo constan los marcadores."""

import csv, json, hashlib
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
import numpy as np
from sofascore import goal_distribution as gd, score_only
from training.train_score_only import replay, HOLD
from training.validate_engine_holdout import release
from training.validate_club_prior import evaluate
from training.validate_strength_guard import summary

OUT = Path(__file__).with_name("score_only_holdout_20261217")
START = date(2026, 1, 1)
END = date(2026, 7, 1)


def run(code):
    raw = score_only.MODEL.read_text(encoding="utf8")
    assert (
        hashlib.sha256(raw.encode()).hexdigest()
        == "bc137647f552d80b946205798d2106155f62d51faa9dbc47437737c30185fd77"
    )
    params = json.loads(raw)
    old = release()
    rows = []
    count = 0
    for g, data in replay(code, START, END):
        count += 1
        if score_only.design(data) is None:
            continue
        assert score_only.eligible(data)
        goals = [g[s][1] for s in ("home", "away")]
        y = 1 - int(np.sign(goals[0] - goals[1]))
        for mode in ("normal", "no_table"):
            if mode == "no_table":
                data = dict(data, standings={})
            x = score_only.design(data)
            rates = score_only.rates(x, params)
            home, away = [
                gd._poisson(dict(shots=v, shots_on_target_p=1, conversion=1), 1)
                for v in rates
            ]
            joint = np.outer(home, away)
            new = [np.tril(joint, -1).sum(), joint.trace(), np.triu(joint, 1).sum()]
            sim = old.run_simulation(data, 10000, 42)
            delta = sim.samples["home_goals"] - sim.samples["away_goals"]
            base = [(delta > 0).mean(), (delta == 0).mean(), (delta < 0).mean()]
            classic = old.build_model(dict(data, use_neural=False))
            z = gd.joint_scores(classic, 1)
            ref = [np.tril(z, -1).sum(), z.trace(), np.triu(z, 1).sum()]
            rows.append(
                [
                    code,
                    g["day"].isoformat(),
                    g["home"][0],
                    g["away"][0],
                    mode,
                    y,
                    *ref,
                    *new,
                    *base,
                    *goals,
                    *rates,
                    sim.samples["home_goals"].mean(),
                    sim.samples["away_goals"].mean(),
                ]
            )
    return count, rows


def compare(rows):
    report = evaluate([r[:15] for r in rows], True)
    report["metrics"]["no_neural"] = report["metrics"].pop("scores")
    report["metrics"]["candidate"] = report["metrics"].pop("history")
    report["delta95"]["no_neural"] = report["delta95"].pop("scores")
    v = np.array([r[15:] for r in rows])
    for m, i in (("candidate", 2), ("v212", 4)):
        error = v[:, i : i + 2] - v[:, :2]
        report["metrics"][m].update(
            team_goals_mae=float(abs(error).mean()),
            total_goals_mae=float(abs(error.sum(1)).mean()),
            total_goals_variance=float(error.sum(1).var()),
            total_bias=float(error.sum(1).mean()),
        )
    return report


def main():
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(run, HOLD))
    rows = [r for count, batch in results for r in batch]
    assert len(rows) == len(set(tuple(r[:5]) for r in rows))
    report = dict(
        total=sum(c for c, b in results),
        by_league={code: len(b) // 2 for code, (c, b) in zip(HOLD, results)},
    )
    for mode in ("normal", "no_table"):
        report[mode] = compare([r for r in rows if r[4] == mode])
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    with OUT.with_suffix(".csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "league day home away mode y classic_h classic_d classic_a new_h new_d new_a v212_h v212_d v212_a hg ag new_hg new_ag old_hg old_ag".split()
        )
        w.writerows(rows)
    print(report["total"], report["by_league"])


if __name__ == "__main__":
    main()
