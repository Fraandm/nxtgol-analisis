"""Reserva temporal y por liga para mezcla de previas sin tarjetas."""

from training.train_blend import (
    TEST,
    TRAIN,
    PROFILES,
    groups,
    arrays,
    KEYS,
    lines,
    strength,
)
from training.validate_engine_holdout import metrics
import numpy as np
import hashlib, json


def main():
    assert not set(TEST) & set(TRAIN)
    assert (
        hashlib.sha256(PROFILES.read_text(encoding="utf8").encode()).hexdigest()
        == "e3d688472de41518decbd22dcc18f3d7cf534ee44423b946ab319767ccd2a185"
    )
    params = json.loads(PROFILES.read_bytes())
    rows, n = groups(TEST)
    assert all("2026-01" <= r[1] < "2026-07" for r in rows)
    y, p, x, a, truth, mask = arrays(rows)
    print(n, len(rows), len(truth))
    result = dict(leagues=n, n=len(rows), totals=len(truth))
    ps = [
        np.exp(p),
        strength.predict(p, x, strength.parameters()),
        strength.predict(p, x, params["weights"]),
    ]
    for label, prob in zip(("base", "preview", "blend"), ps):
        result[label] = dict(
            outcome=metrics(prob, y).tolist(), draw=float(prob[:, 1].mean())
        )
        print(label, np.round(result[label]["outcome"], 5))
    result["draw"] = float((y == 1).mean())
    frac = np.column_stack(
        [params["means"], np.tile(np.array(params["probabilities"])[:, None], (1, 3))]
    )
    new = a[:, :, 0] + (a[:, :, 1] - a[:, :, 0]) * frac
    actual = truth[:, :, None] > lines[:4]
    diffs = []
    for label, model in zip(
        ("base", "preview", "blend"), [a[:, :, 0], a[:, :, 1], new]
    ):
        err = model[:, :, 0] - truth
        hits = ((model[:, :, 1:] >= 0.5) == actual).mean(2)
        loss = ((model[:, :, 1:] - actual) ** 2).mean(2)
        diffs.append(np.column_stack((hits, loss, err, err**2)))
        for i, k in enumerate(KEYS):
            result[label][k] = [
                float(hits[:, i].mean()),
                float(abs(err[:, i]).mean()),
                float(err[:, i].var()),
                float(loss[:, i].mean()),
            ]
            print(k, np.round(result[label][k], 4))
    days, ix = np.unique(
        [r[1] for r, valid in zip(rows, mask) if valid], return_inverse=True
    )
    index = np.random.default_rng(1712).integers(len(days), size=(5000, len(days)))

    def boot(v):
        sums = np.zeros((len(days), 17))
        np.add.at(sums, ix, np.column_stack([np.ones(len(ix)), v]))
        b = sums[index].sum(1)
        hits, loss, err, squared = np.split(b[:, 1:] / b[:, :1], 4, axis=1)
        return np.stack([hits, loss, squared - err**2], axis=2)

    z = boot(diffs[2])
    for m, v in zip(("base", "preview"), diffs):
        result["delta95_" + m] = dict(
            zip(
                KEYS,
                np.quantile(z - boot(v), [0.025, 0.975], axis=0)
                .transpose(1, 2, 0)
                .tolist(),
            )
        )
    PROFILES.with_name("blend_holdout_20261217.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
