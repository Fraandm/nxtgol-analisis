"""Control de estabilidad en épocas recientes. Estas temporadas ya se usaron para volúmenes."""

import json
from pathlib import Path
import numpy as np
from sofascore import volume, discipline
from training.train_discipline import CODES, replay_games
from training.validate_volume import evaluate


def main():
    results = {}
    for year in (23, 24, 25, 26):
        rows = []
        for c in CODES:
            for d, data, x, y, _ in replay_games(c, year):
                current = volume.forecast(data)
                fitted = discipline.forecast(
                    x, data["referee"], discipline.parameters()
                )
                for i, k in enumerate(discipline.NAMES):
                    rows.append(
                        [
                            c,
                            d,
                            "",
                            "",
                            k,
                            y[i],
                            0,
                            current["total"][k],
                            0,
                            fitted[k]["total"],
                            0,
                            *current["over"][k].values(),
                            *fitted[k]["over"].values(),
                        ]
                    )
        results[year] = dict(n=len(rows) // 2)
        for k in discipline.NAMES:
            r = evaluate(rows, k)
            r["volume"] = r.pop("v212")
            for side in ("volume", "experimental"):
                del r[side]["team_mae"]
            print(
                year,
                k,
                len(rows) // 2,
                [
                    [
                        round(r[a][b], 4)
                        for b in ("accuracy", "variance", "bias", "brier", "total_mae")
                    ]
                    for a in ("volume", "experimental")
                ],
            )
            results[year][k] = r
    Path(__file__).with_name("discipline_shift_20261217.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
