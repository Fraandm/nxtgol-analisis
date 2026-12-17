"""Predicción del volumen, sin datos del partido ni cuotas."""

from datetime import date
import json
import numpy as np
from sofascore import volume
from sofascore.simulation import OVER_UNDER_LINES
from training.collect_market import LEAGUES, DEV, fetch
from training.train_market import games
from training.validate_weight import replay, stats

CODES = [c for c in LEAGUES if c not in ("E0", "SP1", "F1", "I1", "D1")]
FIT = DEV + ["2324"]
TUNE = "2425"
CAL = "2526"


def samples(code, season):
    records = []
    for g in games(code, season):
        if season == "2627" and g["day"] >= date(2026, 11, 16):
            continue
        r = g["row"]
        try:
            vals = np.array([[stats(r, s)[key] for key in volume.KEYS] for s in "HA"])
        except (ValueError, KeyError, TypeError):
            continue
        if (
            not np.isfinite(vals).all()
            or vals.min() < 0
            or (vals[:, 0] < vals[:, 1]).any()
        ):
            continue
        records.append(
            (
                g["day"].isoformat(),
                dict(r, HxG=None, AxG=None, Time=r.get("Time") or "12:00"),
                vals,
            )
        )
    if not records:
        return
    names = {r[s + "Team"] for d, r, v in records for s in ("Home", "Away")}
    ids = {n: -i for i, n in enumerate(sorted(names), 1)}
    first = max(
        min(d for d, r, v in records if n in (r["HomeTeam"], r["AwayTeam"]))
        for n in names
    )
    targets = {(d, r["HomeTeam"], r["AwayTeam"]): v for d, r, v in records}
    for day, data, _ in replay(
        [(d, r) for d, r, v in records], ids, 999999, start=first + "Z"
    ):
        x = volume.design(data)
        if x is None:
            continue
        names = tuple(data["teams"][s]["name"] for s in volume.SIDES)
        yield day, data, x, targets[(day, *names)]


def arrays(seasons):
    rows = [(x, y) for s in seasons for c in CODES for _, _, x, y in samples(c, s)]
    return tuple(map(np.stack, zip(*rows)))


def fit(x, y, k):
    a, b = x.reshape(-1, x.shape[-1]), y.reshape(-1, y.shape[-1])
    mean = a.mean(0)
    scale = np.maximum(0.0001, a.std(0))
    z = (a - mean) / scale
    w = np.linalg.solve(z.T @ z + np.eye(z.shape[1]) * k, z.T @ (b - b.mean(0)))
    return dict(
        mean=mean.tolist(),
        scale=scale.tolist(),
        weights=w.tolist(),
        bias=b.mean(0).tolist(),
    )


def main():
    for s in FIT + [TUNE, CAL]:
        for c in CODES:
            fetch((s, c))
    x, y = arrays(FIT)
    v, t = arrays([TUNE])
    quality = {}
    for k in (10, 100, 1000, 5000):
        error = volume.predict(v, fit(x, y, k)) - t
        quality[k] = float(
            np.mean((error.sum(1) ** 2 + error.var(1)) / t.sum(1).var(0))
        )
    best = min(quality, key=quality.get)
    p = fit(np.concatenate([x, v]), np.concatenate([y, t]), best)
    z, b = arrays([CAL])
    total = volume.predict(z, p).sum(1)
    residuals = (b.sum(1) - total) / np.sqrt(np.maximum(total, 1))
    p.update(
        train=len(x),
        tuning=len(t),
        calibration=len(b),
        penalty=best,
        loss=quality,
        lines={k: OVER_UNDER_LINES[k] for k in volume.KEYS},
        residuals={
            k: np.quantile(residuals[:, i], np.linspace(0.001, 0.999, 501))
            .round(6)
            .tolist()
            for i, k in enumerate(volume.KEYS)
        },
    )
    print(len(x), len(t), len(b), quality)
    volume.MODEL.write_text(json.dumps(p, indent=1) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
