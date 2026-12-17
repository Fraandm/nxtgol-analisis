"""Control descriptivo con IDs de equipo y xG en las ligas principales."""

from training.validate_club_prior import evaluate, run, OUT
from training.export_club_prior import TOP, identify, games
from pathlib import Path
import json, csv


def main():
    with (Path(__file__).parent / "data" / "dataset.jsonl").open(encoding="utf8") as f:
        records = [json.loads(l) for l in f]
    rows = []
    for code, tid in TOP.items():
        ids, _ = identify(tid, games(code, 26), records)
        rows.extend(run(code, ids))
    assert all(r[4] >= 5 for r in rows)
    d = evaluate(rows, True)
    print(d["n"], d["delta95"])
    for k, v in d["metrics"].items():
        print(k, v["accuracy"], v["brier"], v["macro_ece"])
    path = OUT.with_name("club_prior_recent_20261217")
    path.with_suffix(".json").write_text(
        json.dumps(d, indent=2) + "\n", encoding="utf8"
    )
    with path.with_suffix(".csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            "league day home away prior y scores_h scores_d scores_a new_h new_d new_a v212_h v212_d v212_a".split()
        )
        w.writerows(rows)


if __name__ == "__main__":
    main()
