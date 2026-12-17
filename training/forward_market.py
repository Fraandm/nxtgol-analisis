"""Congela las previas de días futuros. La puntuación posterior nunca las reemplaza."""

import csv
import hashlib
import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

from training.collect_market import LEAGUES
from training.train_market import price, signals, predict
from training.validate_engine_holdout import release
from training.validate_market import params
from training.validate_weight import replay
from training.validate_strength_guard import summary

ARCHIVE = Path(__file__).with_name("market_forward")
BASE = "https://www.football-data.co.uk/"


def load(url):
    data = subprocess.check_output(
        ["curl.exe", "-fsSL", "--max-time", "30", "--retry", "2", BASE + url]
    )
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    if not rows or "HomeTeam" not in rows[0]:
        raise ValueError(url)
    return rows, hashlib.sha256(data).hexdigest()


def key(row):
    day = datetime.strptime(row["Date"], "%d/%m/%Y").date().isoformat()
    return day, row["Div"], row["HomeTeam"], row["AwayTeam"]


def season(day):
    year = int(day[:4]) - (int(day[5:7]) < 7)
    return f"{year%100:02d}{(year+1)%100:02d}"


def record(folder, item):
    stamp = datetime.now(timezone.utc)
    if item["fixture"][0] <= stamp.date().isoformat():
        return False
    path = folder / (
        hashlib.sha256(json.dumps(item["fixture"]).encode()).hexdigest() + ".json"
    )
    try:
        with path.open("x", encoding="utf8") as f:
            json.dump(
                dict(created=stamp.isoformat(), **item), f, indent=2, ensure_ascii=False
            )
            f.write("\n")
    except FileExistsError:
        return False
    return True


def baseline(old, fixture, history):
    d, c, h, a = key(fixture)
    games = []
    for r in history:
        if not r.get("Date") or key(r)[0] >= d or r["Div"] != c:
            continue
        if not all(
            r.get(k) for k in "FTHG FTAG HS AS HST AST HF AF HC AC HY AY HR AR".split()
        ):
            continue
        games.append(
            (key(r)[0], dict(r, HxG=None, AxG=None, Time=r.get("Time") or "12:00"))
        )
    games.sort(key=lambda t: t[0])
    names = [r[k] for _, r in games for k in ("HomeTeam", "AwayTeam")]
    if min(names.count(h), names.count(a)) < 5:
        return None
    ids = {name: -i for i, name in enumerate(sorted(set(names)), 1)}
    # El generador se detiene antes de incorporar el objetivo.
    games.append(
        (d, dict(fixture, FTHG="0", FTAG="0", Time=fixture.get("Time") or "12:00"))
    )
    _, data, _ = next(replay(games, ids, 999999, start=d))
    sim = old.run_simulation(data, 10000, 42)
    v = sim.samples["home_goals"] - sim.samples["away_goals"]
    return [(v > 0).mean(), (v == 0).mean(), (v < 0).mean()]


def main():
    ARCHIVE.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc).date().isoformat()
    saved = [json.loads(f.read_bytes()) for f in ARCHIVE.glob("*.json")]
    seen = {tuple(r["fixture"]) for r in saved}
    files = {}

    def current(d, c):
        path = f"mmz4281/{season(d)}/{c}.csv"
        if path not in files:
            files[path] = load(path)
        return files[path]

    old = release()
    pending = []
    for entry in saved:
        d, c, h, a = entry["fixture"]
        if d >= now:
            continue
        rows, _ = current(d, c)
        outcomes = [
            r["FTR"]
            for r in rows
            if r.get("Date")
            and key(r) == (d, c, h, a)
            and r.get("FTR") in ("H", "D", "A")
        ]
        if len(outcomes) == 1:
            pending.append((entry, "HDA".index(outcomes[0])))
    if pending:
        y = np.array([r[1] for r in pending])
        for k in ("v212", "raw", "market"):
            print(
                k, len(y), summary(np.array([r[0][k] for r in pending]), y)["accuracy"]
            )
    fixtures, digest = load("fixtures.csv")
    added = 0
    for r in fixtures:
        if r.get("Div") not in LEAGUES or not r.get("Date"):
            continue
        k = key(r)
        d, c, h, a = k
        if d <= now or k in seen:
            continue
        odds = price(r, "HDA")
        totals = price(r, [">2.5", "<2.5"])
        if not odds or not totals:
            print("Mercado incompleto", k)
            continue
        rows, source = current(d, c)
        base = baseline(old, r, rows)
        if base is None:
            print("Historial insuficiente", k)
            continue
        offset, x = signals(odds, totals)
        p = predict(offset, x, params()["market"]["weights"])
        item = dict(
            fixture=k,
            odds=odds,
            totals=totals,
            v212=base,
            raw=np.exp(offset).tolist(),
            market=p.tolist(),
            fixture_hash=digest,
            history_hash=source,
        )
        if record(ARCHIVE, item):
            added += 1
            print("Guardado", k)
    print("Nuevos", added, "previos", len(saved), "resueltos", len(pending))


if __name__ == "__main__":
    main()
