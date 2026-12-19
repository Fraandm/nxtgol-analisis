"""Series de resultados y estadísticas observadas en el historial local."""

from datetime import datetime, timezone
import json

KINDS = {"team", "league", "referee"}
LIMIT = 60


def query(service, kind, name):
    if kind not in KINDS:
        raise ValueError("Tipo de tendencia no válido.")
    name = (name or "").strip()
    if len(name) > 160:
        raise ValueError("Nombre demasiado largo.")
    result = {"kind": kind, "name": name, "names": [], "points": []}
    if service.storage is None:
        return result

    with service.storage._connection() as db:
        db.create_function("fold_name", 1, lambda value: (value or "").strip().casefold())
        if kind == "team":
            names = "SELECT home_name FROM matches WHERE status='finished' UNION SELECT away_name FROM matches WHERE status='finished'"
        elif kind == "league":
            names = "SELECT DISTINCT tournament FROM matches WHERE status='finished'"
        else:
            names = """SELECT DISTINCT trim(coalesce(referee, '')) FROM (
                SELECT json_extract(payload, '$.referee.name') AS referee FROM matches
                WHERE status='finished' AND json_valid(payload)
                UNION ALL
                SELECT json_extract(a.payload, '$.referee.name') FROM analyses a
                JOIN matches m ON m.id=a.match_id
                WHERE m.status='finished' AND json_valid(a.payload))"""
        if not name:
            result["names"] = sorted((row[0] for row in db.execute(names) if row[0]), key=str.casefold)
            return result

        filters = {
            "team": "(fold_name(m.home_name)=:name OR fold_name(m.away_name)=:name)",
            "league": "fold_name(m.tournament)=:name",
            "referee": """fold_name(coalesce(json_extract(r.payload, '$.referee.name'),
                CASE WHEN json_valid(m.payload) THEN json_extract(m.payload, '$.referee.name') END))=:name""",
        }
        rows = db.execute(
            f"""SELECT m.*, json_extract(a.payload, '$.actual.totals') AS totals,
                   json_extract(a.payload, '$.actual.home') AS home_stats,
                   json_extract(a.payload, '$.actual.away') AS away_stats
               FROM matches m
               LEFT JOIN analyses a ON a.id=(
                   SELECT id FROM analyses
                   WHERE match_id=m.id AND json_valid(payload)
                     AND json_extract(payload, '$.actual.status')='finished'
                     AND json_extract(payload, '$.actual.stats_available')=1
                     AND json_extract(payload, '$.actual.score')=(m.home_score || '-' || m.away_score)
                   ORDER BY id DESC LIMIT 1)
               LEFT JOIN analyses r ON :kind='referee' AND r.id=(
                   SELECT id FROM analyses
                   WHERE match_id=m.id AND json_valid(payload)
                     AND json_extract(payload, '$.referee.name') IS NOT NULL
                   ORDER BY id DESC LIMIT 1)
               WHERE m.status='finished' AND m.home_score IS NOT NULL AND m.away_score IS NOT NULL
                   AND {filters[kind]}
               ORDER BY m.start_timestamp DESC, m.day DESC, m.id DESC LIMIT :limit""",
            {"kind": kind, "name": name.casefold(), "limit": LIMIT},
        ).fetchall()

    result["points"] = [_point(row, kind, name) for row in reversed(rows)]
    return result


def _point(row, kind, name):
    day = row["day"]
    if not day and row["start_timestamp"]:
        day = datetime.fromtimestamp(row["start_timestamp"], timezone.utc).date().isoformat()
    home, away = row["home_score"], row["away_score"]
    stats = row["totals"]
    goals_against = None
    goals = home + away
    if kind == "team":
        is_home = (row["home_name"] or "").strip().casefold() == name.casefold()
        goals, goals_against = (home, away) if is_home else (away, home)
        stats = row["home_stats"] if is_home else row["away_stats"]
    observed = json.loads(stats) if stats else {}
    return {
        "id": row["id"], "day": day, "home": row["home_name"], "away": row["away_name"],
        "score": f"{home}-{away}", "goals": goals, "goals_against": goals_against,
        "cards": observed.get("cards"), "fouls": observed.get("fouls"),
        "shots": observed.get("shots"), "corners": observed.get("corners"),
    }
