"""Ajuste con datos de clubes de SofaScore hasta 2025."""

from collections import defaultdict, Counter
from itertools import groupby
import json, hashlib
from pathlib import Path
import numpy as np
from sofascore import keeper, volume
from sofascore.simulation import TEAM_SAVE_LINES, OVER_UNDER_LINES
from training.train_neural import _table_context
from training.train_volume import fit
from training.train_experimental_strength import fit as multinomial
from training.train_discipline import outcome


def games():
    seen = set()
    for name in ("dataset", "dataset_extra"):
        with (Path(__file__).parent / "data" / (name + ".jsonl")).open(
            encoding="utf8"
        ) as f:
            for line in f:
                r = json.loads(line)
                if (
                    r["date"][:4] >= "2026"
                    or r["tournament_id"] in (7, 480)
                    or r["id"] in seen
                ):
                    continue
                seen.add(r["id"])
                yield r


def replay(rows):
    history = defaultdict(list)
    tables = defaultdict(lambda: defaultdict(Counter))
    for day, batch in groupby(
        sorted(rows, key=lambda r: r["date"]), key=lambda r: r["date"][:10]
    ):
        batch = list(batch)
        for r in batch:
            comp = (r["tournament_id"], r["season_id"])
            table = tables[comp]
            data = dict(
                teams={},
                match=dict(
                    start_timestamp=r["timestamp"],
                    tournament=dict(id=r["tournament_id"]),
                ),
                standings={},
                use_neural=True,
            )
            for s in volume.SIDES:
                t = r[s + "_team_id"]
                prior = history[comp, t][:10]
                assert not prior or prior[0]["date"][:10] < day
                data["teams"][s] = dict(name=r[s + "_team"], matches=prior)
                data["match"][s + "_team"] = dict(id=t, name=r[s + "_team"])
                standing = _table_context(table, t)
                data["standings"][s] = dict(
                    standing, matches=standing["matches_played"]
                )
            x = keeper.design(data)
            if x is None:
                continue
            if any(r[s].get("saves") is None for s in volume.SIDES):
                continue
            y = np.array([[r[s]["saves"]] for s in volume.SIDES])
            label = 1 - int(np.sign(r["home_score"] - r["away_score"]))
            yield day, r, data, x, y, label
        for r in batch:
            comp = (r["tournament_id"], r["season_id"])
            for s, a in zip(volume.SIDES, reversed(volume.SIDES)):
                t = r[s + "_team_id"]
                goals = r[s + "_score"]
                other = r[a + "_score"]
                tables[comp][t].update(
                    matches=1,
                    goals_for=goals,
                    goals_against=other,
                    points=3 if goals > other else int(goals == other),
                )
                history[comp, t].insert(0, r[s])


def result_features(x):
    base = outcome(x)
    delta = x[0, 33:37] - x[1, 33:37]
    extra = np.zeros((3, 5))
    extra[0, :4] = delta
    extra[2] = -extra[0]
    extra[1, 4] = abs(delta[0] - delta[1])
    return np.column_stack((base, extra))


def main():
    rows = [(d, x, y, label) for d, r, data, x, y, label in replay(games())]
    dates = np.array([r[0] for r in rows])
    x, y, labels = [np.stack([r[i] for r in rows]) for i in (1, 2, 3)]
    train = dates < "2025-01-01"
    tune = (dates >= "2025-01-01") & (dates < "2025-07-01")
    cal = dates >= "2025-07-01"
    loss = {}
    for k in (10, 100, 1000, 5000):
        e = keeper.estimate(x[tune], fit(x[train], y[train], k)) - y[tune]
        loss[k] = float((e**2).mean() + (e.sum(1) ** 2).mean())
    best = min(loss, key=loss.get)
    params = fit(x[~cal], y[~cal], best)
    p = keeper.estimate(x[cal], params)

    def quantile(v, r):
        return (
            np.quantile(
                (r - v) / np.sqrt(np.maximum(1, v)), np.linspace(0.001, 0.999, 501)
            )
            .round(6)
            .tolist()
        )

    features = np.stack([result_features(v) for v in x])
    weights = multinomial(np.zeros((len(x), 3)), features, labels, 100)
    params.update(
        train=int(train.sum()),
        tune=int(tune.sum()),
        cal=int(cal.sum()),
        loss=loss,
        k=best,
        lines=dict(team=TEAM_SAVE_LINES, total=OVER_UNDER_LINES["saves"]),
        residual=dict(
            team=quantile(p, y[cal]), total=quantile(p.sum(1), y[cal].sum(1))
        ),
        outcome=weights.tolist(),
    )
    raw = json.dumps(params, indent=1) + "\n"
    keeper.MODEL.write_text(raw, encoding="utf8")
    print(
        train.sum(),
        tune.sum(),
        cal.sum(),
        loss,
        hashlib.sha256(raw.encode()).hexdigest(),
    )


if __name__ == "__main__":
    main()
