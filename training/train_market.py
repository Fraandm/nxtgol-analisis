"""Estimación de tres modelos sin acceder a partidos posteriores a 2021/22."""

import csv
import json
from datetime import datetime
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore.league_ratings import Ratings
from sofascore.market import signals, predict
from training.collect_market import ROOT, LEAGUES, DEV
from training.train_experimental_strength import fit
from training.validate_engine_holdout import metrics

PARAMS = Path(__file__).with_name("market_coefficients.json")


def games(code, season):
    rows = []
    seen = set()
    with (ROOT / f"{season}_{code}.csv").open(
        encoding="utf-8-sig", errors="replace"
    ) as f:
        for r in csv.DictReader(f):
            if not r.get("Date") or not all(
                (r.get(k) or "").isdigit() for k in ("FTHG", "FTAG")
            ):
                continue
            d = datetime.strptime(r["Date"], "%d/%m/%Y").date()
            h, a = r["HomeTeam"], r["AwayTeam"]
            assert (d, h, a) not in seen and r["Div"] == code
            seen.add((d, h, a))
            rows.append(
                dict(day=d, home=[h, int(r["FTHG"])], away=[a, int(r["FTAG"])], row=r)
            )
    if not rows:
        raise ValueError((code, season))
    return sorted(rows, key=lambda g: g["day"])


def price(row, keys):
    try:
        odds = [float(row["Avg" + k]) for k in keys]
        if all(1 < v < 10000 for v in odds):
            return odds
    except (KeyError, TypeError, ValueError):
        pass
    return None


def replay(code, seasons):
    state = Ratings()
    for season in seasons:
        for d, events in groupby(games(code, season), key=lambda g: g["day"]):
            events = list(events)
            state.opening(
                season, d, {e[s][0] for e in events for s in ("home", "away")}
            )
            for g in events:
                (h, hg), (a, ag) = g["home"], g["away"]
                win, draw = state.signals(h, a)
                z = np.zeros((3, 10))
                z[0, :6] = win / 2
                z[2] = -z[0]
                z[1, 6:] = draw
                odds = price(g["row"], "HDA")
                m = signals(odds, price(g["row"], [">2.5", "<2.5"])) if odds else None
                yield season, g, z, m, 0 if hg > ag else 2 if ag > hg else 1
            state.close(d, events)


def main():
    rows = [(s, z, m, y) for code in LEAGUES for s, g, z, m, y in replay(code, DEV)]
    result = {}
    for mode in ("ratings", "market", "combined"):
        data = [r for r in rows if mode == "ratings" or r[2] is not None]
        before = np.array([s != DEV[-1] for s, z, m, y in data])
        y = np.array([r[3] for r in data])
        z = np.stack([r[1] for r in data])
        x = z
        offset = np.zeros((len(y), 3))
        if mode != "ratings":
            offset = np.stack([r[2][0] for r in data])
            x = np.stack([r[2][1] for r in data])
            if mode == "combined":
                x = np.concatenate([x, z], axis=2)
        candidates = {}
        for k in [1, 10, 100, 1000]:
            weights = fit(offset[before], x[before], y[before], k)
            candidates[k] = metrics(
                predict(offset[~before], x[~before], weights), y[~before]
            ).tolist()
        best = min(candidates, key=lambda k: candidates[k][2])
        result[mode] = dict(
            n=len(y),
            dev=int((~before).sum()),
            metrics=candidates,
            penalty=best,
            weights=fit(offset, x, y, best).tolist(),
        )
        print(mode, len(y), best, candidates[best])
    result["primary"] = min(
        ("market", "combined"),
        key=lambda m: result[m]["metrics"][result[m]["penalty"]][2],
    )
    PARAMS.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
