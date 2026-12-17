"""Ajuste exclusivamente anterior a 2023 con resultados internacionales oficiales."""

import csv
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore.international import InternationalRatings, predict
from training.train_experimental_strength import fit
from training.validate_engine_holdout import metrics

DATA = Path(__file__).resolve().parents[1] / "backups/national_20261216"
PARAMS = Path(__file__).with_name("national_coefficients.json")
TEST = {
    "CONCACAF Nations League": 14100,
    "Gold Cup": 140,
    "African Cup of Nations": 270,
    "AFC Asian Cup": 246,
    "Oceania Nations Cup": 22716,
}
OFFICIAL = set(TEST) | {
    "FIFA World Cup",
    "FIFA World Cup qualification",
    "UEFA Euro",
    "UEFA Euro qualification",
    "UEFA Nations League",
    "Copa América",
    "African Cup of Nations qualification",
    "AFC Asian Cup qualification",
    "Gold Cup qualification",
    "Oceania Nations Cup qualification",
    "CONCACAF Championship",
    "CONCACAF Championship qualification",
    "CONCACAF Nations League qualification",
    "Copa América qualification",
}


def events(until):
    path = DATA / "results.csv"
    if not path.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "curl.exe",
                "-fsSL",
                "https://raw.githubusercontent.com/martj42/international_results/master/results.csv",
                "-o",
                str(path),
            ],
            check=True,
        )
    with path.open(encoding="utf-8-sig") as f:
        rows = [
            r
            for r in csv.DictReader(f)
            if r["date"] < until
            and r["tournament"] in OFFICIAL
            and r["home_score"].isdigit()
            and r["away_score"].isdigit()
        ]
    return sorted(rows, key=lambda r: r["date"])


def walk(until, state):
    hist = defaultdict(list)
    for iso, batch in groupby(events(until), key=lambda r: r["date"]):
        day = date.fromisoformat(iso)
        pending = []
        for r in batch:
            h, a = r["home_team"], r["away_team"]
            neutral = r["neutral"].upper() == "TRUE"
            if r["neutral"].upper() not in ("TRUE", "FALSE"):
                raise ValueError(r["neutral"])
            x = state.features(h, a, day, neutral)
            hg, ag = int(r["home_score"]), int(r["away_score"])
            pending.append((h, a, hg, ag, neutral))
            yield r, x, [hist[h][:10], hist[a][:10]], 1 - int(np.sign(hg - ag))
        state.finish_day(day, pending)
        for h, a, hg, ag, neutral in pending:
            for name, goals, against in ((h, hg, ag), (a, ag, hg)):
                hist[name].insert(
                    0,
                    dict(
                        date=iso,
                        start_time=iso + "T00:00:00+00:00",
                        goals_for=goals,
                        goals_against=against,
                        home=name == h,
                        stats_available=False,
                    ),
                )


def main():
    samples = [
        (r["date"], x, y)
        for r, x, hist, y in walk("2023-01-01", InternationalRatings())
        if r["date"] >= "1980" and min(map(len, hist)) >= 5
    ]
    x = np.stack([r[1] for r in samples])
    y = np.array([r[2] for r in samples])
    train = np.array([r[0] < "2016" for r in samples])
    offset = np.zeros((len(y), 3))
    validation = {}
    for penalty in (1.0, 10.0, 100.0, 1000.0):
        weights = fit(offset[train], x[train], y[train], penalty)
        p = predict(x[~train], weights)
        validation[penalty] = metrics(p, y[~train]).tolist()
    best = min(validation, key=lambda k: validation[k][2])
    final = fit(offset, x, y, best)
    res = dict(
        n=len(y),
        validation_count=int((~train).sum()),
        validation=validation,
        penalty=best,
        cutoff=max(r[0] for r in samples),
        coefficients=final.tolist(),
    )
    print(res)
    PARAMS.write_text(json.dumps(res, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()


def export():
    from training.validate_international import identities, ALIASES
    from sofascore.international import MODEL

    ids = identities()
    state = InternationalRatings()
    for _ in walk("2026-12-17", state):
        pass
    teams = {}
    for name in sorted(state.last):
        key = ids.get(ALIASES.get(name, name))
        if key is None or state.n[name] < 5:
            continue
        assert str(key) not in teams, name
        teams[str(key)] = dict(
            name=name,
            last=state.last[name].isoformat(),
            scores=state.scores[name].tolist(),
        )
    payload = dict(
        through=max(state.last.values()).isoformat(),
        teams=teams,
        coefficients=json.loads(PARAMS.read_bytes())["coefficients"],
    )
    MODEL.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf8"
    )
    print(len(teams), payload["through"])
