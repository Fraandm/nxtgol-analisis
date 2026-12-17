"""Contraste de integración, simulación y variabilidad de líneas."""

from pathlib import Path
from collections import defaultdict
import json
import numpy as np
from sofascore import simulation as sim, count_distribution as cd
from training.validate_keeper import replay, games
from training.train_volume import samples

OUT = Path(__file__).with_name("count_precision_20261217.json")


def cases():
    regular = list(replay(games()))
    sparse = list(samples("E1", "2627"))
    for source, rows in (("external", regular), ("basic", sparse)):
        for i in np.linspace(0, len(rows) - 1, 6).astype(int):
            data = rows[i][2 if source == "external" else 1]
            yield source, data
            # Estado sintético de directo para auditar los desplazamientos.
            actual = dict(
                status="live",
                minute=53,
                score="1-0",
                home=dict(
                    shots=8, shots_on_target=3, saves=2, corners=2, fouls=7, cards=1
                ),
                away=dict(
                    shots=6, shots_on_target=2, saves=1, corners=3, fouls=5, cards=2
                ),
            )
            yield source + "_live", dict(data, actual=actual)


def vector(totals, sides):
    return np.array(
        [
            d["over"]
            for block in [
                *(totals[k] for k in sim.OVER_UNDER_LINES if k != "goals"),
                sides["home"],
                sides["away"],
            ]
            for d in block.values()
        ]
    )


def empirical(draws):
    return np.array(
        [
            np.mean(draws["total_" + k] > t)
            for k, lines in sim.OVER_UNDER_LINES.items()
            if k != "goals"
            for t in lines
        ]
        + [
            np.mean(draws[s + "_saves"] > t)
            for s in ("home", "away")
            for t in sim.TEAM_SAVE_LINES
        ]
    )


def check():
    reports = []
    for index, (name, data) in enumerate(cases()):
        result = sim.run_simulation(data, 250000, 73 + index)
        state = sim.live_state(data)
        model = result.model
        first = result.summary()
        alt = sim.simulate_match(data, 1000, 987)
        assert first["probabilities"] == alt["probabilities"]
        assert first["totals"] == alt["totals"] and first["teams"] == alt["teams"]
        args = (model, state, sim.OVER_UNDER_LINES, sim.TEAM_SAVE_LINES)
        normal = cd.markets(*args)
        reference = cd.markets(*args, order=40, beta_order=12)
        p = vector(*normal[:2])
        q = vector(*reference[:2])
        mc = empirical(result.samples)
        batches = np.stack(
            [
                empirical({k: v[i : i + 10000] for k, v in result.samples.items()})
                for i in range(0, 250000, 10000)
            ]
        )
        reports.append(
            dict(
                route=name,
                attack=model["neural"].get("attack_model"),
                max_delta=float(abs(p - q).max()),
                intervals_equal=normal[2] == reference[2],
                max_mc_delta=float(abs(p - mc).max()),
                mc_mae=float(abs(p - mc).mean()),
                mc_sd=float(batches.std(0, ddof=1).mean()),
                flips=int(((batches >= 0.5) != (p >= 0.5)).sum()),
            )
        )
    OUT.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf8")
    print(
        len(reports),
        sum(r["intervals_equal"] for r in reports),
        max(r["max_delta"] for r in reports),
        max(r["max_mc_delta"] for r in reports),
        np.mean([r["mc_mae"] for r in reports]),
        np.mean([r["mc_sd"] for r in reports]),
        sum(r["flips"] for r in reports),
    )


if __name__ == "__main__":
    check()
