"""Separación temporal de copas inglesas, sin información del partido en curso."""

import json, hashlib
from collections import defaultdict, Counter
from itertools import groupby
from datetime import datetime
import numpy as np
from training.collect_cups import CUPS, LEAGUES, ROOT
from training.validate_engine_holdout import incorporate, metrics, release
from training.train_experimental_strength import fit
from sofascore import cup


def replay(end):
    events = {}
    for year in range(2016, end + 1):
        for code in LEAGUES + CUPS:
            for g in json.loads((ROOT / f"{code}_{year}.json").read_bytes()):
                assert events.setdefault(g["id"], g) == g
    history = defaultdict(list)
    table = defaultdict(Counter)
    for day, group in groupby(
        sorted(events.values(), key=lambda g: g["date"]), lambda g: g["date"][:10]
    ):
        batch = list(group)
        for g in batch:
            if g["league"] not in CUPS:
                continue
            index = CUPS.index(g["league"])
            match = dict(
                start_timestamp=datetime.fromisoformat(
                    g["date"].replace("Z", "+00:00")
                ).timestamp(),
                status_type="notstarted",
                tournament=dict(
                    name=cup.CUPS[index], id=[19, 21][index], category="England"
                ),
            )
            data = dict(match=match, teams={}, standings={}, use_neural=True)
            for s in ("home", "away"):
                team = g[s][0]
                match[s + "_team"] = dict(id=-int(team), name=team)
                data["teams"][s] = dict(name=team, matches=history[team][:10])
            # En la vuelta la prórroga puede corresponder al empate en el global.
            if g["extra"] and (g["leg"] or {}).get("value") == 2:
                continue
            label = 1 if g["extra"] else 1 - int(np.sign(g["home"][1] - g["away"][1]))
            yield g, data, cup.features(data), label
        for g in batch:
            if g["extra"]:
                continue
            incorporate(g, history, table)
            for s in ("home", "away"):
                history[g[s][0]][0]["tournament"] = (cup.TIERS + cup.CUPS)[
                    (LEAGUES + CUPS).index(g["league"])
                ]


def train():
    rows = [
        (f[0], y)
        for g, d, f, y in replay(2023)
        if "2016-08" <= g["date"] < "2024" and f is not None
    ]
    x, y = map(np.array, zip(*rows))
    w = fit(np.zeros((len(y), 3)), x, y, 4)
    raw = json.dumps(dict(weights=w.tolist(), n=len(y)), indent=2) + "\n"
    cup.PARAMS.write_text(raw, encoding="utf8")
    print(len(y), hashlib.sha256(raw.encode()).hexdigest(), w)


if __name__ == "__main__":
    train()
