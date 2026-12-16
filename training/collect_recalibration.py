"""Descarga únicamente datos de equipos para la evaluación de ligas externas."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

LEAGUES = {"750", "3906", "3907", "3913", "3937", "3939", "3960", "8316", "21231"}


def fetch(day):
    path = Path(sys.argv[1]) / (day + ".json")
    if path.exists():
        return
    url = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=" + day + "&limit=500"
    data = json.loads(subprocess.check_output(["curl.exe", "--compressed", "-fsSL", "--retry", "3", url]))
    rows = []
    for e in data["events"]:
        league = e["uid"].split("~")[1].split(":")[1]
        if league not in LEAGUES or e["status"]["type"]["name"] != "STATUS_FULL_TIME":
            continue
        row = dict(league=league, id=e["id"], date=e["date"])
        for c in e["competitions"][0]["competitors"]:
            side = c["homeAway"]
            row[side] = dict(team=c["team"]["id"], goals=int(c["score"]),
                             stats={s["name"]:s["displayValue"] for s in c.get("statistics", [])})
        rows.append(row)
    path.write_text(json.dumps(rows), encoding="utf8")


if __name__ == "__main__":
    Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
    end = date(2026, 12, 15)
    days = [(end - timedelta(days=i)).strftime("%Y%m%d") for i in range(106)]
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, days))
