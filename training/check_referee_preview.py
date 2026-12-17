"""Impacto de la regla instalada frente al volumen sin árbitro en las mismas previas."""

from pathlib import Path
import json
from training.train_discipline import replay_games, CODES
from training.validate_volume import evaluate
from sofascore import volume


def main():
    report = {}
    for year in (23, 24, 25, 26):
        rows = []
        count = 0
        for code in CODES:
            for d, data, _, y, _ in replay_games(code, year):
                data["match"]["tournament"] = dict(
                    category="England",
                    name={
                        "E0": "Premier League",
                        "E1": "Championship",
                        "E2": "League One",
                        "E3": "League Two",
                    }[code],
                )
                original = volume.forecast(dict(data, referee=None))
                updated = volume.forecast(data)
                count += int("referee_matches" in updated)
                assert original["over"]["cards"] == updated["over"]["cards"]
                rows.append(
                    [
                        code,
                        d,
                        "",
                        "",
                        "fouls",
                        y[0],
                        0,
                        original["total"]["fouls"],
                        0,
                        updated["total"]["fouls"],
                        0,
                        *original["over"]["fouls"].values(),
                        *updated["over"]["fouls"].values(),
                    ]
                )
        r = evaluate(rows, "fouls")
        r["volume"] = r.pop("v212")
        for m in ("volume", "experimental"):
            del r[m]["team_mae"]
        r.update(n=len(rows), adjusted=count)
        report[year] = r
        print(
            year,
            len(rows),
            count,
            *[
                [
                    round(r[k][j], 5)
                    for j in ("accuracy", "brier", "variance", "total_mae")
                ]
                for k in ("volume", "experimental")
            ],
        )
    Path(__file__).with_name("discipline_preview_20261217.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
