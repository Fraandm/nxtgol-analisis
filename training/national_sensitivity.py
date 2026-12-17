"""Sensibilidad del resultado a los 90 minutos, sin volver a ajustar pesos."""

import csv
import json
from collections import defaultdict

from training.train_international import events, DATA
from training.validate_international import OUT, identities, ALIASES, evaluate


def main():
    def key(row):
        return row["date"], row["home_team"], row["away_team"]

    goals = defaultdict(list)
    with (DATA / "goalscorers.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["date"] >= "2023":
                goals[key(r)].append(r)
    scores = {
        key(r): [int(r[k + "_score"]) for k in ("home", "away")]
        for r in events("2026-12-17")
    }
    known, regular, groups = [], [], []
    ids = identities()
    changed = []
    with OUT.with_suffix(".csv").open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            h, a = r["home"], r["away"]
            k = r["date"], h, a
            row = [
                "ALL",
                *k,
                int(r["prior_min_capped"]),
                int(r["actual"]),
                *[float(r[x]) for x in list(r)[-6:]],
            ]
            if all(ALIASES.get(t, t) in ids for t in (h, a)):
                known.append(row)
            if r["tournament"] == "CONCACAF Nations League" and r["date"][:7] in {
                "2023-03",
                "2023-09",
                "2023-10",
                "2024-09",
                "2024-10",
                "2026-09",
                "2026-10",
            }:
                groups.append(row)
            detail = goals[k]
            if not all(g["minute"].isdigit() for g in detail):
                continue
            if [sum(g["team"] == t for g in detail) for t in (h, a)] != scores[k]:
                continue
            x, z = [
                sum(g["team"] == t and int(g["minute"]) <= 90 for g in detail)
                for t in (h, a)
            ]
            label = 0 if x > z else 2 if z > x else 1
            if label != row[5]:
                changed.append(k)
            regular.append(row[:5] + [label] + row[6:])
    combined = {tuple(r[1:4]): r for r in groups + regular}
    comparable = [combined[tuple(r[1:4])] for r in known if tuple(r[1:4]) in combined]
    report = dict(
        comparable90=evaluate(comparable),
        regular90=evaluate(list(combined.values())),
        known=evaluate(known),
        verified90=evaluate(regular),
        changed=changed,
    )
    OUT.with_name("national_sensitivity_20261216.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    for k in ("regular90", "known", "verified90"):
        r = report[k]
        print(
            k,
            r["matches"],
            r["v212"]["accuracy"],
            r["ratings"]["accuracy"],
            r["limits95"]["d_accuracy"],
        )
    print(changed)


if __name__ == "__main__":
    main()
