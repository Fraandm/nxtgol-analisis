"""Calibración 1X2 en ligas externas y una jornada posterior, sin reajustar pesos."""

import json
import sys
from pathlib import Path

import numpy as np

from sofascore import neural
from sofascore.calibration import calibration
from training.validate_retrained import digest, load
from training.validate_weight import fixtures, forecast, replay, summary, START

EXTERNAL = ("EC", "SC1", "SC2", "SC3")
FRESH = "2026-12-15"
EVENTS = {
    "401880825": ("E2", "Barnsley", "Milton Keynes Dons"),
    "401880836": ("E2", "Doncaster", "Oxford"),
    "401880818": ("E2", "Peterboro", "Notts County"),
    "401881345": ("E3", "Colchester", "Port Vale"),
    "401878520": ("SC1", "Dunfermline", "Morton"),
}


def fresh_rows(path):
    events = json.loads(path.read_text(encoding="utf8"))["events"]
    found = set()
    for event in events:
        key = event["id"]
        if key not in EVENTS:
            continue
        if (key in found or event["date"][:10] != FRESH
                or event["status"]["type"]["name"] != "STATUS_FULL_TIME"):
            raise ValueError(key)
        found.add(key)
        code, home, away = EVENTS[key]
        teams = {c["homeAway"]: c for c in event["competitions"][0]["competitors"]}
        yield code, dict(HomeTeam=home, AwayTeam=away, Time=event["date"][11:16],
                         FTHG=teams["home"]["score"], FTAG=teams["away"]["score"],
                         result_only=True)
    if found != set(EVENTS):
        raise ValueError("Faltan resultados")


def evaluate(folder, models, fresh):
    rows, outcomes = [], []
    predictions = [[] for _ in models]
    extra = list(fresh_rows(folder / "espn.json")) if fresh else []
    codes = sorted({c for c, _ in extra}) if fresh else EXTERNAL
    for code in codes:
        games = sorted(fixtures(folder / (code + ".csv")), key=lambda g: (g[0], g[1]["Time"]))
        if any(r["Div"] != code for _, r in games):
            raise ValueError(code)
        names = sorted({r[k] for _, r in games for k in ("HomeTeam", "AwayTeam")})
        ids = {name: -i for i, name in enumerate(names, 1)}
        games.extend((FRESH, r) for c, r in extra if c == code)
        if len({(d,r["HomeTeam"],r["AwayTeam"]) for d,r in games}) != len(games):
            raise ValueError("Partidos repetidos")
        for day, analysis, actual in replay(games, ids, -1, start=FRESH if fresh else START):
            winner = 1 - int(np.sign(actual[0] - actual[1]))
            outcomes.append(winner)
            scores = []
            for model, pred in zip(models, predictions):
                expected, p = forecast(model, analysis, 161200 + len(rows) + 1000*int(fresh))
                pred.append(p)
                scores.append([np.abs(actual-expected).mean(), np.sum((p-np.eye(3)[winner])**2),
                               -np.log(max(p[winner], 1e-12))])
            rows.append((code, day, scores))
        print(code, len(rows), file=sys.stderr, flush=True)
    result = dict(matches=len(rows), by_league={c: sum(r[0] == c for r in rows) for c in codes},
                  calibration=[calibration(p, outcomes) for p in predictions])
    result["means"] = np.mean([r[2] for r in rows], axis=0).tolist()
    if not fresh:
        result["comparisons"] = [
            summary([(c,d,[s[i],s[2]]) for c,d,s in rows]) for i in (0,1)]
    return result


def main(folder):
    paths = [neural.MODEL_PATH, folder.parent / "candidate_20261216/neural_model.npz",
             folder / "neural_model.npz"]
    models = [load(path) for path in paths]
    prior = json.loads(Path(__file__).with_name("validation_20261216.json").read_text())
    if [digest(p) for p in paths[:2]] != [m["sha256"] for m in prior["models"]]:
        raise ValueError("Modelos de referencia distintos")
    if len(models[2]["feature_names"]) != 160:
        raise ValueError("Faltan las variables nuevas")
    report = dict(metrics=["MAE", "Brier 1X2", "log loss"], numpy=np.__version__,
                  models=[dict(sha256=digest(p), weight=m["gbm_weight"],
                               features=len(m["feature_names"])) for p,m in zip(paths,models)],
                  sources={p.name:digest(p) for p in folder.iterdir()
                           if p.suffix == ".csv" or p.name == "espn.json"},
                  fresh=evaluate(folder, models, True), external=evaluate(folder, models, False))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
