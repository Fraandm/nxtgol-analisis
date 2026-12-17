"""Descarga resultados y estadísticas públicas por equipo, sin datos de jugadores."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "backups" / "engine_holdout_20261216"
NEW = {"20956", "21231", "3955", "750", "8316", "3937"}
EXTERNAL = {"620", "640", "650", "660", "715", "3904", "3928", "3929",
            "3934", "3943", "3949", "20956"}
END = date(2026, 12, 16)
START = date(2026, 8, 1)
URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={}&limit=500"


def fetch(day):
    path = DATA / (day + ".json")
    if path.exists():
        return
    raw = subprocess.check_output(["curl.exe", "--compressed", "-fsSL", "--max-time", "45",
                                   "--retry", "3", URL.format(day)])
    games = []
    for event in json.loads(raw)["events"]:
        league = event["uid"].split("~")[1].split(":")[1]
        if league not in NEW | EXTERNAL or event["status"]["type"]["name"] != "STATUS_FULL_TIME":
            continue
        if event["date"][:10].replace("-", "") != day:
            continue
        row = dict(id=event["id"], league=league, date=event["date"])
        for team in event["competitions"][0]["competitors"]:
            stats = {s["name"]:s["displayValue"] for s in team.get("statistics", [])}
            row[team["homeAway"]] = [team["team"]["id"], int(team["score"])] + [
                stats.get(k) for k in ("totalShots", "shotsOnTarget", "wonCorners", "foulsCommitted")]
        games.append(row)
    path.write_text(json.dumps(games), encoding="utf8")


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, [(END - timedelta(days=i)).strftime("%Y%m%d")
                              for i in range((END - START).days + 1)]))
