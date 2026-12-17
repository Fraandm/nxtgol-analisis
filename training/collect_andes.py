"""Reserva geográfica de clubes sudamericanos, enero a junio de 2026."""

from concurrent.futures import ThreadPoolExecutor
from training.collect_keeper import get, ROOT as SOURCE
import json

ROOT = SOURCE.parent / "andes_20261217"
CODES = ("per.1", "chi.1", "col.1", "ecu.1")


def collect(code):
    path = ROOT / (code + ".json")
    if path.exists():
        return
    dates = get(code + "/scoreboard?dates=20260307")["leagues"][0]["calendar"]
    for d in dates:
        if not "2026-01" <= d[:7] <= "2026-06":
            continue
        cache = ROOT / (code + "_" + d[:10] + ".json")
        if cache.exists():
            continue
        batch = []
        for e in get(code + "/scoreboard?dates=" + d[:10].replace("-", ""))["events"]:
            if (
                e["status"]["type"]["name"] != "STATUS_FULL_TIME"
                or not "2026-01" <= e["date"][:7] <= "2026-06"
            ):
                continue
            g = dict(id=e["id"], league=code, date=e["date"])
            for t in e["competitions"][0]["competitors"]:
                s = {r["name"]: r["displayValue"] for r in t.get("statistics", [])}
                g[t["homeAway"]] = [t["team"]["id"], int(t["score"])] + [
                    s.get(k)
                    for k in (
                        "totalShots",
                        "shotsOnTarget",
                        "wonCorners",
                        "foulsCommitted",
                    )
                ]
            batch.append(g)
        cache.write_text(json.dumps(batch), encoding="utf8")
    games = {}
    for f in ROOT.glob(code + "_*.json"):
        for g in json.loads(f.read_bytes()):
            assert games.setdefault(g["id"], g) == g
    assert games
    path.write_text(
        json.dumps(sorted(games.values(), key=lambda g: g["date"])), encoding="utf8"
    )
    print(code, len(games), flush=True)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(collect, CODES))
