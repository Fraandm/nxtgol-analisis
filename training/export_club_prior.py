"""Identificación por varias coincidencias de fecha, marcador y localía."""

from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import json
from training.collect_club_prior import TOP
from training.train_club_prior import games, walk, State
from training.validate_club_prior import params
from sofascore.club_prior import MODEL


def identify(tid, fixtures, records):
    def key(day, h, a):
        return day, h, a

    matches = defaultdict(list)
    for g in fixtures:
        matches[key(g["day"].isoformat(), g["hg"], g["ag"])].append(g)
    candidates = defaultdict(Counter)
    labels = {}
    for r in records:
        if r["tournament_id"] != tid or r["date"] < "2026-07":
            continue
        exact = matches[key(r["date"][:10], r["home_score"], r["away_score"])]
        for g in exact:
            for s in ("home", "away"):
                t = r[s + "_team_id"]
                labels[t] = r[s + "_team"]
                candidates[g[s]][t] += 1
    mapping = {}
    for name, count in candidates.items():
        c = count.most_common()
        if c[0][1] >= 2 and (len(c) == 1 or c[0][1] > c[1][1]):
            mapping[name] = c[0][0]
    assert len(mapping) == len(set(mapping.values()))
    for g in fixtures:
        for name in (g["home"], g["away"]):
            if name not in mapping:
                print(tid, name, {labels[i]: n for i, n in candidates[name].items()})
    return mapping, labels


def main():
    with (Path(__file__).parent / "data" / "dataset.jsonl").open(encoding="utf8") as f:
        records = [json.loads(l) for l in f]
    out = dict(coef=params()["history"]["coef"], leagues={})
    for code, tid in TOP.items():
        current = games(code, 26)
        ids, labels = identify(tid, current, records)
        state = State()
        for _ in walk(code, range(7, 27), state):
            pass
        cutoff = max(state.last.values())
        assert cutoff < date(2026, 12, 17)
        out["leagues"][str(tid)] = dict(
            through=cutoff.isoformat(),
            level=state.level.tolist(),
            teams={
                str(t): dict(
                    name=labels[t],
                    strength=state.teams[name].tolist(),
                    last=state.last[name].isoformat(),
                )
                for name, t in ids.items()
                if state.n[name] >= 5
            },
        )
        print(code, len(ids), cutoff)
    MODEL.write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
