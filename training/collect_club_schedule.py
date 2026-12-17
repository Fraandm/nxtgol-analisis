"""Resultados previos para vincular equipos y calendario para la prueba prospectiva."""

from datetime import date, timedelta
import json, subprocess
from concurrent.futures import ThreadPoolExecutor
from training.collect_engine_holdout import URL
from training.collect_club_prior import ROOT

ESPN = {"700": "E0", "710": "F1", "720": "D1", "730": "I1", "740": "SP1"}
CACHE = ROOT / "schedule"


def fetch(day, refresh=False):
    path = CACHE / (day.isoformat() + ".json")
    if path.exists() and not refresh:
        return json.loads(path.read_bytes())
    raw = subprocess.check_output(
        [
            "curl.exe",
            "--compressed",
            "-fsSL",
            "--retry",
            "2",
            "--max-time",
            "20",
            URL.format(day.strftime("%Y%m%d")),
        ]
    )
    rows = []
    events = json.loads(raw)["events"]
    assert len(events) < 500
    for e in events:
        league = e["uid"].split("~")[1].split(":")[1]
        if league not in ESPN:
            continue
        item = dict(
            id=e["id"],
            code=ESPN[league],
            kickoff=e["date"],
            status=e["status"]["type"]["name"],
        )
        for t in e["competitions"][0]["competitors"]:
            item[t["homeAway"]] = dict(
                id=int(t["team"]["id"]),
                name=t["team"]["displayName"],
                score=t.get("score"),
            )
        rows.append(item)
    path.write_text(json.dumps(rows), encoding="utf8")
    return rows


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True)
    start = date(2026, 10, 22)
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                fetch,
                [
                    start + timedelta(days=i)
                    for i in range((date(2026, 12, 25) - start).days)
                ],
            )
        )
