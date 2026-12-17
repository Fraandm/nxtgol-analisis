"""Reserva externa de competiciones no empleadas en los informes anteriores."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from training.collect_engine_holdout import URL, EXTERNAL, NEW
from training.collect_recalibration import LEAGUES as PRIOR

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "backups" / "strength_utc_20261216"
START, END = date(2026, 7, 1), date(2026, 12, 16)
TEST_START = "2026-11-16"
# Brasil A, Perú, Uruguay y Argentina usan el ID de SofaScore conocido del modelo.
NATIVE = {"630":325, "670":406, "680":30743, "745":155}
LEAGUES = set(NATIVE) | set("4007 3933 3945 760 770 8097 8301 4005 20955 19945 23633 18505 3932 23541".split())


DEV = (EXTERNAL | NEW | PRIOR) - {"3904"}
TRAIN_END = "2026-11-07"


def fetch(day):
    path = DATA / (day + ".json")
    if path.exists():
        return
    raw = subprocess.check_output(["curl.exe", "--compressed", "-fsSL", "--max-time", "40",
                                   "--retry", "3", URL.format(day)])
    games = []
    events = json.loads(raw)["events"]
    if len(events) >= 500:
        raise ValueError("Día truncado: "+day)
    for event in events:
        league = event["uid"].split("~")[1].split(":")[1]
        if league not in LEAGUES | DEV or event["status"]["type"]["name"] != "STATUS_FULL_TIME":
            continue
        utc_day = event["date"][:10]
        if not START.isoformat() <= utc_day <= END.isoformat():
            continue
        if league in DEV and utc_day > TRAIN_END:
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
                              for i in range((END - START).days + 2)]))
