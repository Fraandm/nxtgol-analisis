"""Comprobación de porteros y fuerza relativa en dos ligas externas."""

from collections import defaultdict
from datetime import datetime
from pathlib import Path
import json, csv, hashlib

import numpy as np
from sofascore import keeper, volume
from sofascore.international import predict
from training.collect_keeper import ROOT, LEAGUES, KEYS
from training.train_keeper import replay, result_features
from training.validate_engine_holdout import release
from training.validate_strength_guard import summary

OUT = Path(__file__).with_name("keeper_holdout_20261217")


def games():
    seen = set()
    for league in LEAGUES:
        for fixture in json.loads((ROOT / (league + ".json")).read_bytes()):
            raw = json.loads((ROOT / (fixture["id"] + ".json")).read_bytes())
            assert raw["id"] not in seen and raw["league"] == league
            seen.add(raw["id"])
            assert "2026-01" <= raw["date"][:7] <= "2026-06"
            r = dict(
                id=raw["id"],
                league=league,
                date=raw["date"],
                season_id=2026,
                tournament_id=325 if league == "bra.1" else 242,
                timestamp=int(
                    datetime.fromisoformat(
                        raw["date"].replace("Z", "+00:00")
                    ).timestamp()
                ),
            )
            for s in volume.SIDES:
                team = raw[s]
                r[s + "_team_id"] = -int(team["id"])
                r[s + "_team"] = team["name"]
                r[s + "_score"] = team["score"]
                r[s] = dict(
                    date=raw["date"][:10],
                    start_time=raw["date"],
                    home=s == "home",
                    goals_for=team["score"],
                    stats_available=all(team.get(k) is not None for k in KEYS),
                )
                for key in ("shots", "shots_on_target", "fouls", "corners", "saves"):
                    r[s][key] = team.get(key)
                r[s]["cards"] = (
                    None
                    if None in (team.get("red"), team.get("yellow"))
                    else team["red"] + team["yellow"]
                )
            for s, a in zip(volume.SIDES, reversed(volume.SIDES)):
                r[s]["goals_against"] = r[a]["goals_for"]
                for k in volume.KEYS + ("saves",):
                    r[s][k + "_against"] = r[a][k]
            yield r


def evaluate(rows):
    report = dict(n=len(rows))
    blocks = defaultdict(list)
    for i, r in enumerate(rows):
        blocks[r["league"], datetime.fromisoformat(r["day"]).isocalendar()[:2]].append(
            i
        )
    groups = list(blocks.values())
    ids = np.random.default_rng(171226).integers(len(groups), size=(5000, len(groups)))
    y = np.array([r["actual"] for r in rows])
    labels = np.array([r["outcome"] for r in rows])
    results = []
    for m in ("v212", "keeper"):
        estimate = np.array([r[m]["counts"] for r in rows])
        p = np.array([r[m]["over"] for r in rows])
        target = y[:, :, None] > np.array(
            [[1.5, 2.5, 3.5], [1.5, 2.5, 3.5], [5.5, 7.5, 9.5]]
        )
        error = estimate - y
        hit = (p >= 0.5) == target
        loss = (p - target) ** 2
        q = np.array([r[m]["winner"] for r in rows])
        report[m] = dict(result=summary(q, labels))
        outputs = []
        for name, k in [("total", slice(2, 3)), ("team", slice(0, 2))]:
            e = error[:, k]
            report[m][name] = dict(
                mae=float(abs(e).mean()),
                variance=float(e.var()),
                bias=float(e.mean()),
                rmse=float(np.sqrt((e**2).mean())),
                accuracy=float(hit[:, k].mean()),
                brier=float(loss[:, k].mean()),
                by_line=hit[:, k].mean((0, 1)).tolist(),
            )
            outputs.extend(
                [
                    abs(e).mean(1),
                    (e**2).mean(1),
                    hit[:, k].mean((1, 2)),
                    loss[:, k].mean((1, 2)),
                ]
            )
        outputs.append((q.argmax(1) == labels).astype(float))
        results.append(np.stack(outputs, axis=1))
    diff = results[1] - results[0]
    sums = np.array([[len(ix), *diff[ix].sum(0)] for ix in groups])
    boot = sums[ids].sum(1)
    bounds = np.quantile(boot[:, 1:] / boot[:, :1], [0.025, 0.975], axis=0).T.tolist()
    report["difference95"] = dict(
        zip(
            "mae mse accuracy brier team_mae team_mse team_accuracy team_brier result_accuracy".split(),
            bounds,
        )
    )
    return report


def main():
    assert (
        hashlib.sha256(keeper.MODEL.read_text().encode()).hexdigest()
        == "8b089cfac0f5791f67146d9c0cee10b99ca924f807c9b79056baf3274efe14c4"
    )
    old = release()
    source = list(games())
    rows = []
    for d, r, data, x, y, label in replay(source):
        sim = old.run_simulation(data, 10000, 42)
        h, a = [sim.samples[s + "_goals"] for s in volume.SIDES]
        base = [(h > a).mean(), (h == a).mean(), (h < a).mean()]
        new = keeper.forecast(data)
        q = predict(result_features(x), keeper.parameters()["outcome"])
        b = dict(counts=[], over=[], winner=base)
        k = dict(counts=[], over=[], winner=q.tolist())
        for side in ("home", "away", "total"):
            v = sim.samples[side + "_saves"]
            b["counts"].append(float(v.mean()))
            b["over"].append([(v > float(t)).mean() for t in new[side]["over"]])
            k["counts"].append(new[side]["mean"])
            k["over"].append(list(new[side]["over"].values()))
        rows.append(
            dict(
                day=d,
                league=r["league"],
                id=r["id"],
                actual=[int(y[0, 0]), int(y[1, 0]), int(y.sum())],
                outcome=label,
                v212=b,
                keeper=k,
            )
        )
    result = dict(
        downloaded=len(source),
        all=evaluate(rows),
        leagues={c: evaluate([r for r in rows if r["league"] == c]) for c in LEAGUES},
    )
    OUT.with_suffix(".json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    OUT.with_suffix(".jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf8"
    )
    for name, r in [("all", result["all"]), *result["leagues"].items()]:
        print(name, r["n"])
        for m in ("v212", "keeper"):
            print(
                m,
                *[
                    round(r[m][q][k], 4)
                    for q in ("total", "team")
                    for k in ("accuracy", "brier", "mae", "variance")
                ],
                r[m]["result"]["accuracy"],
            )


if __name__ == "__main__":
    main()
