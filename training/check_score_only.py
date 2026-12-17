"""Verificación de la ruta integrada y control con estadísticas ocultas."""

from pathlib import Path
import os, json, csv
from unittest.mock import patch
import numpy as np
from training.validate_score_only import START, END, HOLD, OUT, replay, release
from training.validate_keeper import games, replay as full
from sofascore import simulation as sim, volume, goal_distribution as gd


def verify():
    with OUT.with_suffix(".csv").open(encoding="utf8") as f:
        records = {
            (r["league"], r["day"], r["home"], r["away"], r["mode"]): r
            for r in csv.DictReader(f)
        }
    deltas = []
    flips = 0
    for c in HOLD:
        for g, data in replay(c, START, END):
            for mode in ("normal", "no_table"):
                key = c, g["day"].isoformat(), g["home"][0], g["away"][0], mode
                r = records.get(key)
                if not r:
                    continue
                if mode == "no_table":
                    data = dict(data, standings={})
                model = sim.build_model(data)
                assert model["neural"]["attack_model"] == "score_only_poisson_v1"
                joint = gd.joint_scores(model, 1)
                p = np.array(
                    [np.tril(joint, -1).sum(), joint.trace(), np.triu(joint, 1).sum()]
                )
                target = np.array([float(r["new_" + s]) for s in "hda"])
                deltas.append(float(abs(p - target).max()))
                flips += int(p.argmax() != target.argmax())
    assert len(deltas) == len(records)
    print(len(deltas), max(deltas), flips)
    return dict(rows=len(deltas), max_delta=max(deltas), flips=flips)


def masked():
    old = release()
    rows = []
    for day, r, data, _, _, _ in full(games()):
        data["match"]["status_type"] = "notstarted"
        for s in volume.SIDES:
            data["teams"][s]["matches"] = [
                {
                    k: v
                    for k, v in t.items()
                    if k in ("home", "date", "start_time", "goals_for", "goals_against")
                }
                for t in data["teams"][s]["matches"]
            ]
        base = old.run_simulation(data, 10000, 42)
        new = sim.simulate_match(data, 1000, 42)
        assert new["model"]["neural"]["attack_model"] == "score_only_poisson_v1"
        for k in (*volume.KEYS, "saves"):
            total = sum(r[s][k] for s in volume.SIDES)
            old_p = [
                (base.samples["total_" + k] > t).mean() for t in sim.OVER_UNDER_LINES[k]
            ]
            new_p = [
                new["probabilities"]["over_under"][k][str(t)]["over"]
                for t in sim.OVER_UNDER_LINES[k]
            ]
            rows.append(
                [
                    k,
                    total,
                    base.samples["total_" + k].mean(),
                    new["totals"]["mean"][k],
                    *old_p,
                    *new_p,
                ]
            )
    report = {}
    for k in (*volume.KEYS, "saves"):
        a = np.array([r[1:] for r in rows if r[0] == k])
        y = a[:, 0, None] > sim.OVER_UNDER_LINES[k]
        report[k] = {"n": len(y)}
        for i, label in enumerate(("v212", "new")):
            e = a[:, 1 + i] - a[:, 0]
            p = a[:, 3 + 3 * i : 6 + 3 * i]
            report[k][label] = dict(
                mae=float(abs(e).mean()),
                variance=float(e.var()),
                bias=float(e.mean()),
                accuracy=float(((p >= 0.5) == y).mean()),
                brier=float(((p - y) ** 2).mean()),
            )
        print(
            k,
            *[
                [round(v, 4) for v in report[k][label].values()]
                for label in ("v212", "new")
            ],
        )
    return report


if __name__ == "__main__":
    with patch.dict(os.environ, SOFASCORE_EXPERIMENTAL_1X2="1"):
        result = dict(integration=verify(), masked=masked())
    OUT.with_name("score_only_preview_20261217.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
