"""Reentrenamiento temporal, consolidación por jornada y promoción conservadora."""
import argparse
import hashlib
import inspect
import json
import tempfile
import time
import traceback
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
from pathlib import Path

import numpy as np

from sofascore import adaptive, ensemble as e, probability_calibration
from training.away_metrics import report as away_report

ROOT = Path(__file__).resolve().parent


def load_rows(folder, incumbent=None, *, freeze_from=None, through=None):
    def read(path):
        with path.open(encoding="utf8") as f:
            for line in f:
                yield json.loads(line)
    matches = {r["id"]: r for name in ("dataset_extra", "dataset")
               for r in read(folder/(name+".jsonl"))}
    squads = {r["id"]: r for r in read(folder/"lineups.jsonl") if r.get("available")}
    elo = defaultdict(float)
    histories = defaultdict(lambda: deque(maxlen=10))
    tables = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    rows = []
    incumbent_features = []
    last_result_day = 0
    frozen = None
    def when(r):
        return e.day(r["date"])
    for day, group in groupby(sorted(matches.values(), key=when), when):
        if not day:
            continue
        if through and day > through:
            break
        if freeze_from and day >= freeze_from and frozen is None:
            frozen = dict(elo)
        current = elo if frozen is None else frozen
        games = list(group)
        updates = []
        for r in games:
            a, b = r["home_team"], r["away_team"]
            h, v = r["home_score"], r["away_score"]
            if h is None or v is None:
                continue
            last_result_day = day
            league = r["tournament_id"]
            table = tables[league, r["season_id"]]
            order = sorted(table, key=lambda t: table[t][:2], reverse=True)
            standings = {side: dict(matches=table[team][2], position=order.index(team)+1)
                         for side, team in zip(e.SIDES, (a, b)) if team in order}
            month = date.fromordinal(day).month
            stage = e.importance({"round": "playoff" if league == 7 and 2 <= month <= 5 else ""}, standings)
            prior = [histories[a], histories[b]]
            f = [e.form(history, day, current) for history in prior]
            gap = elo[a]-elo[b]
            y = 0 if h > v else 1 if h == v else 2
            if min(z[-1] for z in f) >= 3:
                lineup = squads.get(r["id"], {})
                values = e.lineup_features(*(lineup.get(s) or {} for s in e.SIDES))
                current_gap = current.get(a, 0) - current.get(b, 0)
                vector = e.features(*f, current_gap, values, stage)
                vector += e.strength_features(prior, day, current, (a, b))
                rows.append((day, str(league), vector, y))
                if incumbent is not None:
                    ratings = incumbent["ratings"]
                    old_form = [e.form(histories[t], day, ratings) for t in (a, b)]
                    old_gap = ratings.get(a, 0)-ratings.get(b, 0)
                    old_vector = e.features(*old_form, old_gap, values, stage)
                    if incumbent.get("strength_v2"):
                        old_vector += e.strength_features(prior, day, ratings, (a, b))
                    incumbent_features.append(old_vector)
            updates.append((r, table, a, b, h-v, 24*(1-y/2-1/(1+10**(-(gap+55)/400)))))
        for r, table, a, b, diff, delta in updates:
            for t, side, sign in [(a, "home", 1), (b, "away", -1)]:
                elo[t] += sign*delta
                histories[t].append(r[side])
                table[t][0] += 3 if sign*diff > 0 else int(diff == 0)
                table[t][1] += sign*diff
                table[t][2] += 1
    return rows, dict(elo), incumbent_features, last_result_day


def fit(x, y):
    from catboost import CatBoostClassifier
    from sklearn.neural_network import MLPClassifier
    mu, std = x.mean(axis=0), np.maximum(x.std(axis=0), .01)
    nn = MLPClassifier(hidden_layer_sizes=(16,), alpha=2., random_state=42,
                       max_iter=160, early_stopping=True).fit((x-mu)/std, y)
    cb = CatBoostClassifier(iterations=110, depth=4, learning_rate=.05, verbose=False,
                            random_seed=42, thread_count=2, allow_writing_files=False).fit(x, y)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td)/"cb.json"
        cb.save_model(str(path), format="json")
        trees = [dict(tests=[[s["float_feature_index"], s["border"]] for s in t["splits"]],
                      leaves=np.reshape(t["leaf_values"], (-1, 3)).tolist())
                 for t in json.loads(path.read_bytes())["oblivious_trees"]]
    groups = [x[y == cl] for cl in range(3)]
    model = dict(nn=[[v.tolist() for v in layer] for layer in (nn.coefs_, nn.intercepts_)],
                 mean=mu.tolist(), std=std.tolist(), trees=trees,
                 bayes=[[g.mean(axis=0).tolist() for g in groups],
                        [(g.var(axis=0)+.1*std**2).tolist() for g in groups],
                        [len(g)/len(x) for g in groups]])
    if x.shape[1] == 28:
        from sklearn.linear_model import LogisticRegression
        penalty = {"alpha": 10.} if "alpha" in inspect.signature(LogisticRegression).parameters else {"C": .1}
        relative = LogisticRegression(**penalty, max_iter=500).fit(e.contrasts(x), y)
        model.update(strength_v2=True, linear=[relative.coef_.tolist(), relative.intercept_.tolist()])
    raw = e.components(x, model)
    if "linear" in model:
        np.testing.assert_allclose(raw[:, -1], relative.predict_proba(e.contrasts(x)), atol=1e-6)
    np.testing.assert_allclose(raw[:, 1], cb.predict_proba(x), atol=1e-6)
    np.testing.assert_allclose(raw[:, 0], nn.predict_proba((x-mu)/std), atol=1e-6)
    return model


def specialist(raw, y, parent=None):
    target = np.eye(3)[y]
    weights = np.array(parent["weights"]) if parent else np.ones(raw.shape[1])/raw.shape[1]
    prior = weights.copy()
    for _ in range(200):
        err = (weights @ raw)-target
        gradient = np.einsum("ijk,ik->j", raw, err)/len(y)
        weights *= np.exp(-2*(gradient+(.025 if parent else .003)*(weights-prior)))
        weights /= weights.sum()
    ratio = (target.sum(axis=0)+60)/((weights @ raw).sum(axis=0)+60)
    return dict(weights=weights.tolist(), correction=ratio.tolist(), n=len(y))


def predict(model, x, leagues):
    return e.combine(e.components(x, model), x, leagues, model)


def metrics(p, y):
    return dict(n=len(y), away=away_report(y, p), accuracy=float(np.mean(p.argmax(axis=1)==y)),
                draw_bias=float(np.mean(p[:, 1] - (y == 1))),
                draw_brier=float(np.mean((p[:, 1] - (y == 1))**2)),
                brier=float(np.mean(np.sum((p-np.eye(3)[y])**2, axis=1))),
                log_loss=float(-np.log(np.maximum(p[np.arange(len(y)), y], 1e-12)).mean()))


def beats(candidate, reference):
    return (candidate["n"] == reference["n"] >= 500 and candidate["accuracy"] > reference["accuracy"]
            and candidate["brier"] < reference["brier"] and candidate["log_loss"] < reference["log_loss"])


def write_json(destination, payload, **options):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=destination.parent,
                                     delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(payload, handle, allow_nan=False, **options)
        except BaseException:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def fit_blend(x, y, leagues, train, tune):
    model = fit(x[train], y[train])
    raw = e.components(x, model)
    model["global"] = specialist(raw[tune], y[tune])
    model["leagues"] = {}
    for league in sorted(set(leagues[tune])):
        selected = tune & (leagues == league)
        if selected.sum() >= 50:
            model["leagues"][league] = specialist(raw[selected], y[selected], model["global"])
    return model, raw


def adapt(model, raw, x, y, leagues, tune, calibration, dates):
    # Reserve later full days for estimating confidence after probability calibration.
    days = dates[calibration]
    split = days[len(days)//2] if len(days) else 0
    adjust = calibration & (dates < split)
    confidence = calibration & (dates >= split)
    model.pop("calibrator", None)
    model["adaptive"] = adaptive.fit(raw[tune], x[tune], leagues[tune], y[tune], model)
    mixed = e.combine(raw, x, leagues, model)
    model["calibrator"] = probability_calibration.fit(mixed[adjust], y[adjust])
    # A short time window can have atypical outcome frequencies.
    model["calibration_weight"] = float(adjust.sum() / (adjust.sum() + 2000))
    return e.combine(raw, x, leagues, model), confidence


def promote_pending(destination, report, pending):
    """Recheck both identities after waiting for the prospective cohort."""
    if not all(path.is_file() for path in (destination, report, pending)):
        return False
    audit = json.loads(report.read_bytes())
    if not audit.get("passed") or audit.get("promoted"):
        return False
    if (audit.get("incumbent_sha256") != hashlib.sha256(destination.read_bytes()).hexdigest()
            or audit.get("candidate_sha256") != hashlib.sha256(pending.read_bytes()).hexdigest()):
        return False
    from training.prospective import approved
    if not approved(pending, pending.with_suffix(".db")):
        return False
    pending.replace(destination)
    audit["promoted"] = True
    write_json(report, audit, indent=2)
    return True


def run(folder, destination, promote):
    report = destination.with_suffix(".validation.json")
    pending = destination.with_suffix(".pending.json")
    if promote and promote_pending(destination, report, pending):
        print("Candidato verificado y promovido al espacio experimental")
        return
    if pending.exists():
        print("Candidato pendiente de evaluación prospectiva", pending)
        return
    old = json.loads(destination.read_bytes()) if destination.exists() else None
    rows, elo, incumbent_features, last_result_day = load_rows(folder, old)
    if not rows:
        print("Sin partidos válidos para el entrenamiento")
        return
    dates, leagues, x, y = map(np.asarray, zip(*rows))
    last = json.loads(report.read_bytes())["until"] if report.exists() else 0
    cutoff = max(last, old["until"] if old else 0)
    test = (dates > cutoff) if cutoff else dates >= dates[int(len(rows)*.85)]
    if test.sum() < 500 or (~test).sum() < 1000:
        print("Reserva nueva insuficiente", test.sum())
        return
    train_days = dates[~test]
    train = dates < train_days[int(.70*len(train_days))]
    tune = ~train & (dates < train_days[int(.88*len(train_days))])
    calibrate = ~train & ~tune & ~test
    if min(train.sum(), tune.sum(), calibrate.sum()) < 30 or len(set(y[train])) < 3:
        print("Particiones de entrenamiento, ajuste o calibración insuficientes")
        return
    # Match deployed inference: no Elo updates during the evaluation window.
    replay, _, _, _ = load_rows(folder, freeze_from=int(dates[test].min()))
    x[test] = np.asarray([row[2] for row in replay])[test]
    model, raw = fit_blend(x, y, leagues, train, tune)
    static = e.combine(raw[test], x[test], leagues[test], model)
    probs, confidence = adapt(model, raw, x, y, leagues, tune, calibrate, dates)
    bins = defaultdict(lambda: [0, 0])
    for p, t in zip(probs[confidence], y[confidence]):
        pair = bins[str(int(p.max()*10))]
        pair[0] += int(p.argmax() == t)
        pair[1] += 1
    until = int(dates.max())
    model.update(confidence=bins, ratings=elo, until=last_result_day,
                 strength_v2=True, version="ensemble-adaptive-"+date.fromordinal(until).isoformat())
    candidate = metrics(probs[test], y[test])
    refs = {name: metrics(raw[test, i], y[test]) for i, name in enumerate(e.model_names(model))}
    refs["static"] = metrics(static, y[test])
    if old:
        refs["incumbent"] = metrics(predict(old, np.asarray(incumbent_features)[test], leagues[test]), y[test])
    passed = all(beats(candidate, reference) for reference in refs.values())
    if old:
        away, previous = candidate["away"], refs["incumbent"]["away"]
        passed = (passed and away["precision"] >= previous["precision"]
                  and away["f1"] >= previous["f1"] and away["brier"] <= previous["brier"])
    audit = dict(until=until, first_test=date.fromordinal(int(dates[test].min())).isoformat(),
                 calibration_n=int(calibrate.sum()-confidence.sum()), confidence_n=int(confidence.sum()),
                 candidate=candidate, references=refs, passed=passed, counts=[int(s.sum()) for s in (train,tune,calibrate,test)],
                 leagues=len(model["leagues"]), weights=model["global"]["weights"])
    # The experimental slot is separate from the primary production forecast.
    if not old:
        write_json(destination, model, separators=(",", ":"))
    elif passed:
        write_json(pending, model, separators=(",", ":"))
        audit["incumbent_sha256"] = hashlib.sha256(destination.read_bytes()).hexdigest()
        audit["candidate_sha256"] = hashlib.sha256(pending.read_bytes()).hexdigest()
    audit["promoted"] = False
    write_json(report, audit, indent=2)
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT/"data")
    parser.add_argument("--output", type=Path, default=e.MODEL)
    parser.add_argument("--promote", action="store_true")
    parser.add_argument("--every-days", type=int, default=0)
    args = parser.parse_args()
    if args.every_days < 0:
        parser.error("--every-days debe ser mayor o igual a cero")
    if args.every_days == 0:
        run(args.data, args.output, args.promote)
    else:
        while True:
            try:
                run(args.data, args.output, args.promote)
            except Exception:
                traceback.print_exc()
            time.sleep(args.every_days*86400)
