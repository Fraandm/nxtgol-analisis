"""Comparación internacional congelada, agrupada por semana ISO."""

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

import numpy as np

from sofascore.international import InternationalRatings, predict
from training.train_international import DATA, PARAMS, TEST, walk
from training.validate_engine_holdout import release, SIDES
from training.validate_league_ratings import evaluate
from training.validate_strength_guard import summary

OUT = Path(__file__).with_name("national_holdout_20261216")
ALIASES = {
    "United States": "USA",
    "Cape Verde": "Cabo Verde",
    "Ivory Coast": "Côte d'Ivoire",
    "East Timor": "East Timor",
    "Congo": "Congo Republic",
    "Timor-Leste": "East Timor",
}


def identities():
    ids = {}
    with (OUT.parent / "data/dataset_national.jsonl").open(encoding="utf8") as f:
        for line in f:
            r = json.loads(line)
            assert r["tournament_id"] not in TEST.values()
            for side in SIDES:
                name, key = r[side + "_team"], r[side + "_team_id"]
                assert ids.setdefault(name, key) == key
    return ids


def baseline(old, r, hist, ids):
    match = dict(
        tournament={"id": TEST[r["tournament"]]},
        start_timestamp=(date.fromisoformat(r["date"]) - date(1970, 1, 1)).days * 86400,
    )
    data = dict(match=match, teams={}, use_neural=True)
    for i, s in enumerate(SIDES):
        name = r[s + "_team"]
        key = ids.get(ALIASES.get(name, name), -1 - i)
        match[s + "_team"] = dict(id=key, name=name, national=True)
        assert hist[i][0]["date"] < r["date"]
        data["teams"][s] = dict(name=name, matches=hist[i])
    sim = old.run_simulation(data, 10000, 42)
    h, a = sim.samples["home_goals"], sim.samples["away_goals"]
    return [(h > a).mean(), (h == a).mean(), (h < a).mean()]


def main():
    raw = PARAMS.read_bytes().replace(b"\r\n", b"\n")
    assert (
        hashlib.sha256(raw).hexdigest()
        == "805e43e0cd4cbd3f65717866b9827721a4d295edcd9c0567ab357a8911ea8b26"
    )
    weights = json.loads(raw)["coefficients"]
    old, ids, state = release(), identities(), InternationalRatings()
    rows, other, wider, naive = [], [], [], []
    excluded = missing = 0
    for r, x, hist, y in walk("2026-12-17", state):
        if r["date"] < "2023":
            continue
        n = min(map(len, hist))
        if n < 5:
            excluded += int(r["tournament"] in TEST)
            continue
        p = predict(x, weights)
        wider.append([y, *p])
        if r["tournament"] not in TEST:
            continue
        h, a = r["home_team"], r["away_team"]
        missing += int(any(ALIASES.get(t, t) not in ids for t in (h, a)))
        base = baseline(old, r, hist, ids)
        rows.append(["ALL", r["date"], h, a, n, y, *base, *p])
        other.append([r["tournament"], r["neutral"]])
        naive.append(
            predict(state.features(h, a, date.fromisoformat(r["date"]), False), weights)
        )
    report = evaluate(rows)
    y = np.array([r[5] for r in rows])
    p = np.array([r[-3:] for r in rows])
    report.update(
        excluded=excluded,
        unknown_id=missing,
        source_sha256=hashlib.sha256((DATA / "results.csv").read_bytes()).hexdigest(),
        assume_home=summary(np.array(naive), y),
        wider=summary(np.array(wider)[:, 1:], np.array(wider, dtype=int)[:, 0]),
    )
    for label, mask in [(k, np.array([t == k for t, _ in other])) for k in TEST] + [
        (str(c), p.max(axis=1) >= c) for c in (0.60, 0.666, 0.70)
    ]:
        if mask.any():
            report[label] = summary(p[mask], y[mask])
    with OUT.with_suffix(".csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            "tournament neutral date home away prior_min_capped actual v212_h v212_d v212_a new_h new_d new_a".split()
        )
        for a, b in zip(other, rows):
            w.writerow(a + b[1:])
    OUT.with_suffix(".json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
