"""Ajuste de fuerza de clubes, sin cuotas del partido objetivo."""

import csv, hashlib, json, math
from datetime import datetime
from itertools import groupby
from pathlib import Path
import numpy as np
from sofascore.club_prior import State, features, predict
from training.collect_club_prior import ROOT, season, CODES, TRAIN
from training.train_experimental_strength import fit
from training.validate_engine_holdout import metrics

PARAMS = Path(__file__).with_name("club_prior_weights.json")


def odds(r):
    for prefix in ("Avg", "BbAv", "B365"):
        try:
            h, d, a = (float(r[prefix + k]) for k in "HDA")
            if not all(1 < q < 500 for q in [h, d, a]):
                continue
            gap = math.log(a / h)
            # Diferencia entre la cuota del empate y la de dos rivales equilibrados.
            pace = math.log(d / math.sqrt(h * a)) + 0.12 * abs(gap)
            return gap, pace
        except (KeyError, TypeError, ValueError):
            continue
    return None


def games(code, i):
    path = ROOT / f"{season(i)}_{code}.csv"
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", errors="replace") as f:
        for r in csv.DictReader(f):
            if not r.get("Date") or not all(
                (r.get(k) or "").isdigit() for k in ("FTHG", "FTAG")
            ):
                continue
            d = datetime.strptime(
                r["Date"],
                "%d/%m/%y" if len(r["Date"].split("/")[-1]) == 2 else "%d/%m/%Y",
            ).date()
            h, a = r["HomeTeam"].strip(), r["AwayTeam"].strip()
            if (d, h, a) in seen:
                raise ValueError((d, h, a))
            seen.add((d, h, a))
            rows.append(
                dict(
                    day=d,
                    home=h,
                    away=a,
                    hg=int(r["FTHG"]),
                    ag=int(r["FTAG"]),
                    price=odds(r),
                    row=r,
                )
            )
    assert rows, code
    return sorted(rows, key=lambda r: r["day"])


def walk(code, years, state):
    for i in years:
        for d, b in groupby(games(code, i), key=lambda g: g["day"]):
            batch = list(b)
            state.open(i, d, {g[s] for g in batch for s in ("home", "away")})
            for g in batch:
                h, a = g["home"], g["away"]
                x = [
                    features(state.teams[h], state.teams[a], state.level, m)
                    for m in (False, True)
                ]
                yield i, g, x, 1 - int(np.sign(g["hg"] - g["ag"])), min(
                    state.n[h], state.n[a]
                )
            state.close(d, batch)


def main():
    rows = [
        (i, x, y)
        for code in CODES
        for i, g, x, y, n in walk(code, TRAIN, State())
        if i > 7
    ]
    mask = np.array([i < 14 for i, x, y in rows])
    y = np.array([y for i, x, y in rows])
    p = {}
    for j, name in enumerate(("scores", "history")):
        x = np.stack([x[j] for i, x, y in rows])
        offset = np.zeros((len(y), 3))
        val = {}
        for k in (1, 10, 100, 1000):
            co = fit(offset[mask], x[mask], y[mask], k)
            val[k] = metrics(predict(x[~mask], co), y[~mask]).tolist()
        k = min(val, key=lambda k: val[k][2])
        p[name] = dict(
            n=len(y),
            dev=int((~mask).sum()),
            validation=val,
            k=k,
            coef=fit(offset, x, y, k).tolist(),
        )
        print(name, len(y), k, val[k])
    raw = json.dumps(p, indent=1) + "\n"
    PARAMS.write_text(raw, encoding="utf8")
    print(hashlib.sha256(raw.encode()).hexdigest())


if __name__ == "__main__":
    main()
