"""Previa por árbitro y rival con períodos disjuntos por temporada."""

import csv
import hashlib
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import groupby
import json
import numpy as np
from sofascore import volume, discipline
from sofascore.simulation import OVER_UNDER_LINES
from training.collect_market import ROOT, fetch
from training.validate_weight import replay, stats
from training.train_experimental_strength import fit

CODES = ("E0", "E1", "E2", "E3")
TRAIN = range(7, 14)
CAL = range(14, 16)
TEST = range(16, 19)


def replay_games(code, year):
    season = f"{year:02d}{year+1:02d}"
    fetch((season, code))
    games = []
    with (ROOT / f"{season}_{code}.csv").open(
        encoding="utf-8-sig", errors="replace"
    ) as f:
        for r in csv.DictReader(f):
            if not r.get("Date") or not r.get("FTHG") or not r.get("FTAG"):
                continue
            d = datetime.strptime(
                r["Date"],
                "%d/%m/%y" if len(r["Date"].split("/")[-1]) == 2 else "%d/%m/%Y",
            )
            if year == 26 and d >= datetime(2026, 11, 16):
                continue
            try:
                v = np.array(
                    [[stats(r, k)[name] for name in volume.KEYS] for k in "HA"]
                )
            except (ValueError, TypeError, KeyError):
                continue
            if not np.isfinite(v).all() or v.min() < 0 or (v[:, 1] > v[:, 0]).any():
                continue
            games.append(
                (
                    d.date().isoformat(),
                    dict(r, Time=r.get("Time") or "12:00", HxG=None, AxG=None),
                    v,
                )
            )
    games.sort(key=lambda g: g[0])
    history = defaultdict(list)
    targets = {}
    first = {}
    for day, batch in groupby(games, key=lambda g: g[0]):
        batch = list(batch)
        for _, r, v in batch:
            h, a = r["HomeTeam"], r["AwayTeam"]
            first.setdefault(h, day)
            first.setdefault(a, day)
            ref = (r.get("Referee") or "").strip()
            prior = history[ref][-6:] if ref else []
            sample = {"matches": len(prior)}
            if prior:
                sample.update(
                    {
                        k + "_per_match": round(float(v), 2)
                        for k, v in zip(discipline.NAMES, np.mean(prior, 0))
                    }
                )
            record = dict(
                sample=sample,
                cards_per_match=(
                    sample.get("cards_per_match") if len(prior) >= 2 else None
                ),
                fouls_per_match=sample.get("fouls_per_match"),
            )
            assert (day, h, a) not in targets
            targets[day, h, a] = record, v.sum(0)[[2, 4]]
        for _, r, v in batch:
            history[(r.get("Referee") or "").strip()].append(v.sum(0)[[2, 4]])
    ids = {name: -i for i, name in enumerate(sorted(first), 1)}
    start = (
        (datetime.fromisoformat(max(first.values())) + timedelta(days=1))
        .date()
        .isoformat()
    )
    for d, data, goals in replay(
        [(d, r) for d, r, v in games], ids, 999999, start=start
    ):
        x = volume.design(data)
        if x is None:
            continue
        names = [data["teams"][s]["name"] for s in volume.SIDES]
        ref, y = targets[(d, *names)]
        data["referee"] = ref
        yield d, data, x, y, 1 - int(np.sign(goals[0] - goals[1]))


def outcome(x):
    a, b = x[:, 1:17]
    scale = np.array([5, 2, 5, 3, 2, 1] * 2 + [1, 1, 1, 1])
    delta = (a - b) / scale
    win = [1, *delta]
    draw = [1, *(abs(delta)), (a[5] + a[11] + b[5] + b[11]) / 4]
    features = np.zeros((3, len(win) + len(draw)))
    features[0, : len(win)] = win
    features[2] = -features[0]
    features[1, len(win) :] = draw
    return features


def records(years):
    rows = [
        (discipline.design(x, data["referee"]), y, outcome(x), label)
        for year in years
        for code in CODES
        for _, data, x, y, label in replay_games(code, year)
    ]
    return tuple(map(np.stack, zip(*rows)))


def main():
    z, y, x, label = records(TRAIN)
    coef = []
    for i in range(2):
        a = z[:, i]
        coef.append(
            np.linalg.solve(
                a.T @ a + np.diag([0, 30, 30, 30, 30]), a.T @ y[:, i]
            ).tolist()
        )
    model = dict(
        coef=coef, n=len(y), weights=fit(np.zeros((len(x), 3)), x, label, 100).tolist()
    )
    z, y, _, _ = records(CAL)
    p = discipline.totals(z, model)
    res = (y - p) / np.sqrt(np.maximum(p, 1))
    model.update(
        cal=len(y),
        lines={k: OVER_UNDER_LINES[k] for k in discipline.NAMES},
        residual={
            k: np.quantile(res[:, i], np.linspace(0.001, 0.999, 501)).round(6).tolist()
            for i, k in enumerate(discipline.NAMES)
        },
    )
    raw = json.dumps(model, indent=1) + "\n"
    discipline.PATH.write_text(raw, encoding="utf8")
    print(model["n"], len(y), coef, hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    main()
