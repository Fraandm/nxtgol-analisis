"""Lectura de pronósticos inmutables. Evalúa solo marcadores definitivos verificados."""

import json, hashlib
from datetime import datetime, timezone, date
from pathlib import Path
from collections import defaultdict
import numpy as np
from training.forward_club import ARCHIVE
from training.collect_club_schedule import CACHE, fetch
from training.validate_strength_guard import summary
from training.forward_market import load, key
from training.validate_weight import stats

MODES = ("v212", "strength", "scores", "history")
FILE = ARCHIVE.with_suffix(".html")
MANIFEST = ARCHIVE.with_suffix(".sha256")


def read():
    paths = sorted(ARCHIVE.glob("*.json"))
    rows = [json.loads(f.read_bytes()) for f in paths]
    hashes = "".join(
        hashlib.sha256(f.read_text(encoding="utf8").encode()).hexdigest()
        + "  "
        + f.name
        + "\n"
        for f in paths
    )
    if hashes != MANIFEST.read_text(encoding="utf8"):
        raise ValueError("Cambió la reserva")
    assert len(rows) == 39 and len(set(r["id"] for r in rows)) == len(rows)
    for r in rows:
        assert datetime.fromisoformat(r["created"]) < datetime.fromisoformat(
            r["kickoff"].replace("Z", "+00:00")
        )
        for m in MODES:
            assert len(r[m]) == 3 and abs(sum(r[m]) - 1) < 1e-8 and min(r[m]) >= 0
    return sorted(rows, key=lambda r: r["kickoff"])


def outcomes(rows):
    CACHE.mkdir(exist_ok=True, parents=True)
    now = datetime.now(timezone.utc).date()
    dates = {date.fromisoformat(r["kickoff"][:10]) for r in rows}
    data = {
        g["id"]: g for d in sorted(dates) if d < now for g in fetch(d, refresh=True)
    }
    results = {}
    for r in rows:
        g = data.get(r["id"])
        if not g or g["status"] != "STATUS_FULL_TIME":
            continue
        if [g[s]["id"] for s in ("home", "away")] != r["espn_ids"] or g["code"] != r[
            "code"
        ]:
            continue
        if g["kickoff"][:10] != r["kickoff"][:10]:
            continue
        h, a = [int(g[s]["score"]) for s in ("home", "away")]
        results[r["id"]] = [h, a]
    return results


def score_counts(rows, scores):
    source = defaultdict(list)
    for c in sorted({r["code"] for r in rows}):
        items, _ = load(f"mmz4281/2627/{c}.csv")
        for item in items:
            if item.get("Date"):
                source[key(item)].append(item)
    observed = defaultdict(list)
    for r in rows:
        matches = source[r["kickoff"][:10], r["code"], r["home"], r["away"]]
        if len(matches) != 1:
            continue
        record = matches[0]
        try:
            if [int(record["FTHG"]), int(record["FTAG"])] != scores[r["id"]]:
                continue
            h, a = stats(record, "H"), stats(record, "A")
        except (ValueError, TypeError, KeyError):
            continue
        for metric, data in r["counts"].items():
            value = h[metric] + a[metric]
            if np.isfinite(value) and value >= 0:
                observed[metric].append((value, data))
    report = {}
    for metric, pairs in observed.items():
        y = np.array([v for v, _ in pairs])
        actual = y[:, None] > np.array([d["lines"] for _, d in pairs])
        report[metric] = {"n": len(y)}
        for mode, probs in (("v212", "base_over"), ("experimental", "new_over")):
            err = np.array([d[mode] for _, d in pairs]) - y
            p = np.array([d[probs] for _, d in pairs])
            report[metric][mode] = dict(
                mae=float(abs(err).mean()),
                variance=float(err.var()),
                accuracy=float(((p >= 0.5) == actual).mean()),
                brier=float(((p - actual) ** 2).mean()),
            )
    return report


def main():
    rows = read()
    scores = outcomes(rows)
    known = [r for r in rows if r["id"] in scores]
    print("Evaluados", len(known), "de", len(rows))
    if known:
        y = np.array(
            [1 - int(np.sign(scores[r["id"]][0] - scores[r["id"]][1])) for r in known]
        )
        report = dict(
            n=len(known),
            scores=scores,
            counts=score_counts(known, scores),
            metrics={k: summary(np.array([r[k] for r in known]), y) for k in MODES},
        )
        ARCHIVE.with_name("club_results_20261217.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf8"
        )
    template = Path(__file__).with_name("club_template.html").read_text(encoding="utf8")
    payload = json.dumps(dict(rows=rows, scores=scores), ensure_ascii=False).replace(
        "<", "\\u003c"
    )
    FILE.write_text(template.replace("__DATA__", payload), encoding="utf8")


if __name__ == "__main__":
    main()
