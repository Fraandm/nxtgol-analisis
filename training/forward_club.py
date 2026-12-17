"""Una única captura por partido, con cuatro pronósticos y líneas de estadísticas."""

from datetime import datetime, timezone
from pathlib import Path
import json
import numpy as np
from sofascore import (
    club_prior,
    volume,
    experimental_strength,
    goal_distribution,
    simulation,
)
from training.collect_club_schedule import CACHE
from training.validate_club_prior import params, release
from training.export_club_prior import TOP, identify, games
from training.validate_weight import replay

ARCHIVE = Path(__file__).with_name("club_forward_20261217")
SIDES = ("home", "away")


def prepare(code, events, records):
    tid = TOP[code]
    current = games(code, 26)
    ids, _ = identify(tid, current, records)
    schedule = []
    for g in events:
        if (
            g["code"] != code
            or g["status"] != "STATUS_FULL_TIME"
            or g["kickoff"][:10] >= "2026-12-17"
        ):
            continue
        record = dict(tournament_id=tid, date=g["kickoff"])
        for s in SIDES:
            record[s + "_team_id"] = g[s]["id"]
            record[s + "_team"] = g[s]["name"]
            record[s + "_score"] = int(g[s]["score"])
        schedule.append(record)
    espn, _ = identify(tid, current, schedule)
    pairs = {
        (
            r["date"][:10],
            r["home_team_id"],
            r["away_team_id"],
            r["home_score"],
            r["away_score"],
        )
        for r in schedule
    }
    matched = [
        g
        for g in current
        if (
            g["day"].isoformat(),
            espn.get(g["home"]),
            espn.get(g["away"]),
            g["hg"],
            g["ag"],
        )
        in pairs
    ]
    assert all(sum(t in (g["home"], g["away"]) for g in matched) >= 2 for t in espn)
    # Una reprogramación no cuenta como evidencia de identidad. Comprobar
    # también su marcador por separado, después de identificar a ambos.
    known = {
        (espn.get(g["home"]), espn.get(g["away"]), g["hg"], g["ag"]) for g in current
    }
    assert all(p[1:] in known for p in pairs)
    if len(matched) != len(schedule):
        print(code, "Fechas discrepantes", len(schedule) - len(matched))
    return current, ids, {v: k for k, v in espn.items()}


def forecast(event, context, model, old):
    code = event["code"]
    current, ids, lookup = context
    h, a = [lookup[event[s]["id"]] for s in SIDES]
    league = model["leagues"][str(TOP[code])]
    day = event["kickoff"][:10]
    assert (
        league["through"] < day
        and max(g["day"].isoformat() for g in current) == league["through"]
    )
    prior = [(g["day"].isoformat(), g["row"]) for g in current]
    prior.append(
        (
            day,
            dict(
                HomeTeam=h, AwayTeam=a, FTHG="0", FTAG="0", Time=event["kickoff"][11:16]
            ),
        )
    )
    _, data, _ = next(replay(prior, ids, TOP[code], start=day))
    data["match"]["status_type"] = "notstarted"
    team = [league["teams"][str(ids[t])]["strength"] for t in (h, a)]
    item = dict(
        id=event["id"],
        code=code,
        home=h,
        away=a,
        kickoff=event["kickoff"],
        through=league["through"],
        team_ids=[ids[h], ids[a]],
        espn_ids=[event[s]["id"] for s in SIDES],
    )
    for name in ("scores", "history"):
        x = club_prior.features(*team, league["level"], name == "history")
        item[name] = club_prior.predict(x, params()[name]["coef"]).tolist()
    result = old.run_simulation(data, 10000, 42)
    diff = result.samples["home_goals"] - result.samples["away_goals"]
    item["v212"] = [(diff > 0).mean(), (diff == 0).mean(), (diff < 0).mean()]
    joint = goal_distribution.joint_scores(result.model, 1)
    alt = experimental_strength.forecast(
        data, result.model, joint, simulation.OVER_UNDER_LINES["goals"]
    )
    if alt:
        item["strength"] = [alt["winner"][s] for s in ("home", "draw", "away")]
    v = volume.forecast(data)
    item["counts"] = {}
    for key in volume.KEYS:
        total = result.samples["total_" + key]
        item["counts"][key] = dict(
            v212=float(total.mean()),
            experimental=v["total"][key],
            lines=list(simulation.OVER_UNDER_LINES[key]),
            base_over=[(total > t).mean() for t in simulation.OVER_UNDER_LINES[key]],
            new_over=list(v["over"][key].values()),
        )
    return item


def store(path, item):
    now = datetime.now(timezone.utc)
    if now >= datetime.fromisoformat(item["kickoff"].replace("Z", "+00:00")):
        return False
    raw = json.dumps(
        dict(created=now.isoformat(), **item),
        ensure_ascii=False,
        indent=1,
        allow_nan=False,
    )
    try:
        with path.open("x", encoding="utf8") as f:
            f.write(raw + "\n")
    except FileExistsError:
        return False
    return True


def main():
    ARCHIVE.mkdir(exist_ok=True)
    events = {
        r["id"]: r for f in CACHE.glob("*.json") for r in json.loads(f.read_bytes())
    }
    fixtures = [
        g
        for g in events.values()
        if g["status"] == "STATUS_SCHEDULED"
        and "2026-12-17" <= g["kickoff"][:10] < "2026-12-25"
    ]
    with (Path(__file__).parent / "data" / "dataset.jsonl").open(encoding="utf8") as f:
        records = [json.loads(l) for l in f]
    model = json.loads(club_prior.MODEL.read_bytes())
    old = release()
    contexts = {
        c: prepare(c, events.values(), records) for c in {g["code"] for g in fixtures}
    }
    added = 0
    for g in fixtures:
        path = ARCHIVE / (g["id"] + ".json")
        if path.exists():
            continue
        item = forecast(g, contexts[g["code"]], model, old)
        added += int(store(path, item))
    print("Calendario", len(fixtures), "nuevos", added)


if __name__ == "__main__":
    main()
