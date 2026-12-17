"""Marcadores de ESPN con división deducida solo de jornadas previas."""

import json
from concurrent.futures import ThreadPoolExecutor
from training.collect_keeper import get, ROOT as SOURCE

ROOT = SOURCE.parent / "cups_20261217"
CUPS = ("eng.fa", "eng.league_cup")
LEAGUES = ("eng.1", "eng.2", "eng.3", "eng.4", "eng.5")


def collect(pair):
    code, year = pair
    path = ROOT / f"{code}_{year}.json"
    if path.exists():
        return
    e = get(f"{code}/scoreboard?dates={year}&limit=1000")["events"]
    assert len(e) < 1000
    out = []
    for event in e:
        status = event["status"]["type"]["name"]
        if status not in ("STATUS_FULL_TIME", "STATUS_FINAL_AET", "STATUS_FINAL_PEN"):
            continue
        comp = event["competitions"][0]
        row = dict(
            date=event["date"],
            league=code,
            id=event["id"],
            neutral=comp.get("neutralSite"),
            extra=status != "STATUS_FULL_TIME",
            leg=comp.get("leg"),
        )
        for t in comp["competitors"]:
            s = {r["name"]: r["displayValue"] for r in t.get("statistics", [])}
            row[t["homeAway"]] = [t["team"]["id"], int(t["score"])] + [
                s.get(k)
                for k in ("totalShots", "shotsOnTarget", "wonCorners", "foulsCommitted")
            ]
        out.append(row)
    path.write_text(json.dumps(out), encoding="utf8")
    print(code, year, len(out), flush=True)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                collect, [(c, y) for y in range(2016, 2027) for c in CUPS + LEAGUES]
            )
        )
