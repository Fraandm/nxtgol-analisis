"""Datos agregados por equipo de ESPN. Primer semestre de 2026."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess, json, time

ROOT = Path(__file__).resolve().parents[1] / "backups" / "keeper_20261217"
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
LEAGUES = ("usa.1", "bra.1")
KEYS = dict(
    shots="totalShots",
    shots_on_target="shotsOnTarget",
    corners="wonCorners",
    fouls="foulsCommitted",
    saves="saves",
    yellow="yellowCards",
    red="redCards",
)


def get(path):
    time.sleep(0.25)
    raw = subprocess.check_output(
        [
            "curl.exe",
            "--compressed",
            "-fsSL",
            "--retry",
            "2",
            "--max-time",
            "25",
            URL + path,
        ]
    )
    return json.loads(raw)


def schedule(league):
    path = ROOT / (league + ".json")
    if path.exists():
        return json.loads(path.read_bytes())
    dates = get(league + "/scoreboard?dates=20260307")["leagues"][0]["calendar"]
    games = {}
    for d in dates:
        if not "2026-01" <= d[:7] <= "2026-06":
            continue
        for event in get(league + "/scoreboard?dates=" + d[:10].replace("-", ""))[
            "events"
        ]:
            if (
                event["status"]["type"]["name"] != "STATUS_FULL_TIME"
                or not "2026-01" <= event["date"][:7] <= "2026-06"
            ):
                continue
            row = dict(id=event["id"], league=league, date=event["date"])
            for t in event["competitions"][0]["competitors"]:
                row[t["homeAway"]] = dict(
                    id=t["team"]["id"],
                    name=t["team"]["displayName"],
                    score=int(t["score"]),
                )
            games[row["id"]] = row
    if not games:
        raise ValueError(league)
    path.write_text(json.dumps(list(games.values())), encoding="utf8")
    return list(games.values())


def collect(g):
    path = ROOT / (g["id"] + ".json")
    if path.exists():
        return
    payload = get(g["league"] + "/summary?event=" + g["id"])
    for t in payload["boxscore"]["teams"]:
        team = g[t["homeAway"]]
        assert team["id"] == t["team"]["id"]
        values = {s["name"]: s["displayValue"] for s in t["statistics"]}
        team.update(
            {
                k: int(values[v]) if str(values.get(v)).isdigit() else None
                for k, v in KEYS.items()
            }
        )
    path.write_text(json.dumps(g), encoding="utf8")


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        records = [g for games in pool.map(schedule, LEAGUES) for g in games]
        print(len(records), flush=True)
        list(pool.map(collect, records))
