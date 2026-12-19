"""Historial local de partidos y predicciones en SQLite.

Se usa desde la interfaz para el cuaderno de predicciones, la sala de
directo y el explorador de datos. No depende de Tkinter ni de la red.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .calibration import calibration


def default_history_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "sofascore-gui" / "history.db"


def _side_from_score(score: Optional[str]) -> Optional[str]:
    if not score or "-" not in str(score):
        return None
    try:
        home, away = str(score).split("-", 1)
        home_i, away_i = int(home), int(away)
    except (TypeError, ValueError):
        return None
    if home_i > away_i:
        return "home"
    if away_i > home_i:
        return "away"
    return "draw"


def _score_parts(score: Optional[str]) -> tuple:
    if not score or "-" not in str(score):
        return None, None
    try:
        home, away = str(score).split("-", 1)
        return int(home), int(away)
    except (TypeError, ValueError):
        return None, None


class HistoryStore:
    """Acceso sencillo a un archivo SQLite local."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path is not None else default_history_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init_schema(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY,
                    day TEXT,
                    status TEXT,
                    start_timestamp INTEGER,
                    tournament_id INTEGER,
                    tournament TEXT,
                    region TEXT,
                    home_id INTEGER,
                    home_name TEXT,
                    away_id INTEGER,
                    away_name TEXT,
                    home_score INTEGER,
                    away_score INTEGER,
                    payload TEXT,
                    updated_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_matches_day ON matches(day);
                CREATE INDEX IF NOT EXISTS idx_matches_names ON matches(home_name, away_name);
                CREATE TABLE IF NOT EXISTS predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER,
                    created_at REAL,
                    model_version TEXT,
                    iterations INTEGER,
                    seed INTEGER,
                    window TEXT,
                    home_name TEXT,
                    away_name TEXT,
                    tournament TEXT,
                    day TEXT,
                    start_timestamp INTEGER,
                    prob_home REAL,
                    prob_draw REAL,
                    prob_away REAL,
                    btts REAL,
                    over25 REAL,
                    expected_home REAL,
                    expected_away REAL,
                    expected_goals REAL,
                    actual_home INTEGER,
                    actual_away INTEGER,
                    actual_status TEXT,
                    actual_score TEXT,
                    payload TEXT,
                    UNIQUE(match_id, iterations, seed, model_version)
                );
                CREATE INDEX IF NOT EXISTS idx_predictions_match ON predictions(match_id);
                CREATE INDEX IF NOT EXISTS idx_predictions_created ON predictions(created_at);
                CREATE TABLE IF NOT EXISTS prematch_predictions (
                    match_id INTEGER PRIMARY KEY,
                    created_at REAL NOT NULL,
                    start_timestamp INTEGER NOT NULL,
                    prob_home REAL, prob_draw REAL, prob_away REAL,
                    expected_goals REAL, tournament TEXT,
                    checked_at REAL NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS prematch_alternatives (
                    match_id INTEGER PRIMARY KEY,
                    created_at REAL NOT NULL,
                    variant TEXT NOT NULL,
                    prob_home REAL NOT NULL, prob_draw REAL NOT NULL, prob_away REAL NOT NULL,
                    regulation_home INTEGER, regulation_away INTEGER
                );
                CREATE TABLE IF NOT EXISTS offline_days(key TEXT PRIMARY KEY,stamp REAL,payload TEXT);
                CREATE TABLE IF NOT EXISTS scouting(match_id INTEGER PRIMARY KEY,payload TEXT);
                CREATE TABLE IF NOT EXISTS workspace_layout(id INTEGER PRIMARY KEY,payload TEXT);
                CREATE TABLE IF NOT EXISTS performance_versions (
                    match_id INTEGER NOT NULL, role TEXT NOT NULL, version TEXT NOT NULL,
                    created_at REAL NOT NULL, kickoff INTEGER NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(match_id, role, version)
                );
                CREATE TABLE IF NOT EXISTS performance_samples (
                    match_id INTEGER PRIMARY KEY, created_at REAL NOT NULL,
                    version TEXT, forecast TEXT, score TEXT, observed TEXT
                );
                CREATE TABLE IF NOT EXISTS analyses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER,
                    created_at REAL,
                    window TEXT,
                    payload TEXT
                );
                CREATE INDEX IF NOT EXISTS by_analysis ON analyses(match_id,id);
                """
            )

    # ------------------------------------------------------------------
    # Partidos
    # ------------------------------------------------------------------
    def save_match(self, match: Dict[str, Any], day: Optional[str] = None) -> None:
        match_id = match.get("id")
        if match_id is None:
            return
        tournament = match.get("tournament") or {}
        home = match.get("home_team") or {}
        away = match.get("away_team") or {}
        if day is None:
            local = str(match.get("start_time_local") or "")
            day = local[:10] if len(local) >= 10 else ""
        values = (
            int(match_id),
            day,
            match.get("status_type"),
            match.get("start_timestamp"),
            tournament.get("id"),
            tournament.get("name"),
            match.get("region"),
            home.get("id"),
            home.get("name"),
            away.get("id"),
            away.get("name"),
            match.get("home_score"),
            match.get("away_score"),
            json.dumps(match, ensure_ascii=False),
            time.time(),
        )
        with self._write_lock, self._connection() as connection:
            connection.execute(
                """
                INSERT INTO matches (
                    id, day, status, start_timestamp, tournament_id, tournament,
                    region, home_id, home_name, away_id, away_name,
                    home_score, away_score, payload, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    day=COALESCE(NULLIF(excluded.day, ''), matches.day),
                    status=excluded.status,
                    start_timestamp=excluded.start_timestamp,
                    tournament_id=excluded.tournament_id,
                    tournament=excluded.tournament,
                    region=excluded.region,
                    home_id=excluded.home_id,
                    home_name=excluded.home_name,
                    away_id=excluded.away_id,
                    away_name=excluded.away_name,
                    home_score=excluded.home_score,
                    away_score=excluded.away_score,
                    payload=excluded.payload,
                    updated_at=excluded.updated_at
                """,
                values,
            )

    def save_matches(
        self, matches: Iterable[Dict[str, Any]], day: str = ""
    ) -> None:
        with self._write_lock, self._connection() as connection:
            for match in matches:
                match_id = match.get("id")
                if match_id is None:
                    continue
                tournament = match.get("tournament") or {}
                home = match.get("home_team") or {}
                away = match.get("away_team") or {}
                connection.execute(
                    """
                    INSERT INTO matches (
                        id, day, status, start_timestamp, tournament_id, tournament,
                        region, home_id, home_name, away_id, away_name,
                        home_score, away_score, payload, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        day=COALESCE(NULLIF(excluded.day, ''), matches.day),
                        status=excluded.status,
                        start_timestamp=excluded.start_timestamp,
                        tournament_id=excluded.tournament_id,
                        tournament=excluded.tournament,
                        region=excluded.region,
                        home_id=excluded.home_id,
                        home_name=excluded.home_name,
                        away_id=excluded.away_id,
                        away_name=excluded.away_name,
                        home_score=excluded.home_score,
                        away_score=excluded.away_score,
                        payload=excluded.payload,
                        updated_at=excluded.updated_at
                    """,
                    (
                        int(match_id),
                        day,
                        match.get("status_type"),
                        match.get("start_timestamp"),
                        tournament.get("id"),
                        tournament.get("name"),
                        match.get("region"),
                        home.get("id"),
                        home.get("name"),
                        away.get("id"),
                        away.get("name"),
                        match.get("home_score"),
                        match.get("away_score"),
                        json.dumps(match, ensure_ascii=False),
                        time.time(),
                    ),
                )

    def update_match_result(self, match: Dict[str, Any]) -> None:
        match_id = match.get("id")
        if match_id is None:
            return
        with self._write_lock, self._connection() as connection:
            connection.execute(
                """
                UPDATE matches SET status=?, home_score=?, away_score=?,
                    payload=?, updated_at=?
                WHERE id=?
                """,
                (
                    match.get("status_type"),
                    match.get("home_score"),
                    match.get("away_score"),
                    json.dumps(match, ensure_ascii=False),
                    time.time(),
                    int(match_id),
                ),
            )
            self._resolve_alternative(connection, match)
            actual_score = self._match_score(match)
            if actual_score not in (None, "—"):
                connection.execute(
                    """
                    UPDATE predictions SET actual_home=?, actual_away=?,
                        actual_status=?, actual_score=?
                    WHERE match_id=?
                    """,
                    (
                        match.get("home_score"),
                        match.get("away_score"),
                        match.get("status_type"),
                        actual_score,
                        int(match_id),
                    ),
                )

    @staticmethod
    def _match_score(match: Dict[str, Any]) -> Optional[str]:
        home = match.get("home_score")
        away = match.get("away_score")
        if home is None or away is None:
            return None
        return f"{home}-{away}"

    def list_matches(
        self,
        query: str = "",
        status: str = "",
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if query:
            clauses.append(
                "(LOWER(home_name) LIKE ? OR LOWER(away_name) LIKE ? "
                "OR LOWER(tournament) LIKE ?)"
            )
            needle = f"%{query.casefold()}%"
            params.extend([needle, needle, needle])
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, int(limit)))
        with self._connection() as connection:
            rows = connection.execute(
                f"""
                SELECT id, day, status, start_timestamp, tournament, region,
                       home_name, away_name, home_score, away_score
                FROM matches
                {where}
                ORDER BY COALESCE(start_timestamp, 0) DESC, id DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Predicciones y análisis
    # ------------------------------------------------------------------
    def save_analysis(self, analysis: Dict[str, Any]) -> None:
        match = analysis.get("match") or {}
        match_id = match.get("id")
        if match_id is None:
            return
        with self._write_lock, self._connection() as connection:
            self._save_observed(connection, analysis)
            connection.execute(
                """
                INSERT INTO analyses (match_id, created_at, window, payload)
                VALUES (?, ?, ?, ?)
                """,
                (
                    int(match_id),
                    time.time(),
                    str(analysis.get("window") or ""),
                    json.dumps(analysis, ensure_ascii=False),
                ),
            )

    def save_prediction(
        self, summary: Dict[str, Any], analysis: Dict[str, Any]
    ) -> Optional[int]:
        meta = summary.get("meta") or {}
        match_id = meta.get("match_id")
        if match_id is None:
            return None
        probabilities = summary.get("probabilities") or {}
        winner = probabilities.get("winner") or {}
        over_under = probabilities.get("over_under") or {}
        over25 = (
            ((over_under.get("goals") or {}).get("2.5") or {}).get("over")
        )
        teams = summary.get("teams") or {}
        home_expected = (teams.get("home") or {}).get("expected") or {}
        away_expected = (teams.get("away") or {}).get("expected") or {}
        totals = (summary.get("totals") or {}).get("mean") or {}
        actual = summary.get("actual") or analysis.get("actual") or {}
        actual_score = actual.get("score")
        actual_home, actual_away = _score_parts(actual_score)
        model_version = str(
            meta.get("model_version")
            or summary.get("model", {}).get("version")
            or "local"
        )
        now = time.time()
        match = analysis.get("match") or {}
        kickoff = match.get("start_timestamp")
        if not isinstance(kickoff, (int, float)) or not math.isfinite(kickoff):
            kickoff = None
        values = (
            int(match_id),
            now,
            model_version,
            int(meta.get("iterations") or 0),
            int(meta.get("seed")) if meta.get("seed") is not None else -1,
            str(meta.get("window") or ""),
            meta.get("home_team"),
            meta.get("away_team"),
            meta.get("tournament"),
            str(meta.get("start_time") or "")[:10],
            kickoff,
            float(winner.get("home") or 0.0),
            float(winner.get("draw") or 0.0),
            float(winner.get("away") or 0.0),
            float(probabilities.get("btts") or 0.0),
            float(over25 or 0.0),
            float(home_expected.get("goals_for") or 0.0),
            float(away_expected.get("goals_for") or 0.0),
            float(totals.get("goals") or 0.0),
            actual_home,
            actual_away,
            actual.get("status"),
            actual_score,
            json.dumps(summary, ensure_ascii=False),
        )
        with self._write_lock, self._connection() as connection:
            connection.execute(
                """
                INSERT INTO predictions (
                    match_id, created_at, model_version, iterations, seed, window,
                    home_name, away_name, tournament, day, start_timestamp,
                    prob_home, prob_draw, prob_away, btts, over25,
                    expected_home, expected_away, expected_goals,
                    actual_home, actual_away, actual_status, actual_score, payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id, iterations, seed, model_version) DO UPDATE SET
                    created_at=excluded.created_at,
                    start_timestamp=COALESCE(excluded.start_timestamp, predictions.start_timestamp),
                    prob_home=excluded.prob_home,
                    prob_draw=excluded.prob_draw,
                    prob_away=excluded.prob_away,
                    btts=excluded.btts,
                    over25=excluded.over25,
                    expected_home=excluded.expected_home,
                    expected_away=excluded.expected_away,
                    expected_goals=excluded.expected_goals,
                    actual_home=COALESCE(excluded.actual_home, predictions.actual_home),
                    actual_away=COALESCE(excluded.actual_away, predictions.actual_away),
                    actual_status=COALESCE(excluded.actual_status, predictions.actual_status),
                    actual_score=COALESCE(excluded.actual_score, predictions.actual_score),
                    payload=excluded.payload
                """,
                values,
            )
            # Una simulación posterior con igual semilla puede sobrescribir
            # el diario, pero nunca la última previsión previa al inicio.
            if (
                kickoff and now < kickoff
                and match.get("status_type") == "notstarted"
                and not summary.get("live")
                and actual.get("status") not in ("live", "finished")
                and actual_home is None and actual_away is None
                and match.get("id") == match_id and not analysis.get("offline")
                and match.get("home_score") is None and match.get("away_score") is None
                and all(type(winner.get(key)) in (int, float) for key in ("home", "draw", "away"))
                and self._valid_probs(values[11:14])
            ):
                connection.execute(
                    """
                    INSERT INTO prematch_predictions (
                        match_id, created_at, start_timestamp, prob_home,
                        prob_draw, prob_away, expected_goals, tournament
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(match_id) DO UPDATE SET
                        created_at=excluded.created_at,
                        start_timestamp=excluded.start_timestamp,
                        prob_home=excluded.prob_home, prob_draw=excluded.prob_draw,
                        prob_away=excluded.prob_away, expected_goals=excluded.expected_goals,
                        tournament=excluded.tournament
                    WHERE excluded.created_at >= prematch_predictions.created_at
                    """,
                    (int(match_id), now, kickoff, *values[11:14], values[18], values[8]),
                )
                connection.execute(
                    """INSERT OR REPLACE INTO performance_samples
                       (match_id,created_at,version,forecast)
                       SELECT match_id,created_at,?,? FROM prematch_predictions
                       WHERE match_id=? AND created_at=?""",
                    (model_version, json.dumps(totals), int(match_id), now),
                )
                self._record_versions(connection, match_id, now, kickoff, model_version, summary)
                # Una nueva previa sin alternativa también invalida el par anterior.
                connection.execute(
                    "DELETE FROM prematch_alternatives WHERE match_id=? AND created_at<=?",
                    (int(match_id), now),
                )
                alternative = summary.get("experimental_1x2") or {}
                probs = alternative.get("winner") or {}
                trio = [probs.get(k) for k in ("home", "draw", "away")]
                if (all(type(v) in (float, int) for v in trio) and self._valid_probs(trio)):
                    variant = "cup" if alternative.get("cup_tiers") else "strength"
                    if alternative.get("continental"):
                        variant = "continental"
                    connection.execute(
                        """INSERT OR IGNORE INTO prematch_alternatives
                           (match_id, created_at, variant, prob_home, prob_draw, prob_away)
                           SELECT match_id, created_at, ?, ?, ?, ? FROM prematch_predictions
                           WHERE match_id=? AND created_at=?""",
                        (variant, *trio, int(match_id), now),
                    )
            if match.get("id") == match_id:
                self._save_observed(connection, analysis)
            row = connection.execute(
                "SELECT id FROM predictions WHERE match_id=? AND iterations=? "
                "AND seed=? AND model_version=?",
                (int(match_id), values[3], values[4], model_version),
            ).fetchone()
        return int(row["id"]) if row else None

    @staticmethod
    def _resolve_alternative(connection, match):
        if match.get("status_type") != "finished" or match.get("id") is None:
            return
        goals = match.get("regulation_score")
        if goals is None and match.get("status_code") == 100:
            goals = [match.get("home_score"), match.get("away_score")]
        if (not isinstance(goals, (tuple, list)) or len(goals) != 2
                or not all(type(g) is int and g >= 0 for g in goals)):
            return
        kickoff = match.get("start_timestamp")
        if not isinstance(kickoff, (int, float)):
            return
        connection.execute(
            """UPDATE performance_samples SET score=?
               WHERE match_id=? AND created_at < ?""",
            (f"{goals[0]}-{goals[1]}", int(match["id"]), kickoff),
        )
        connection.execute(
            """UPDATE prematch_alternatives SET regulation_home=?, regulation_away=?
               WHERE match_id=? AND created_at < ?""", (*goals, int(match["id"]), kickoff)
        )

    def _save_observed(self, connection, analysis):
        match = analysis.get("match") or {}
        self._resolve_alternative(connection, match)
        actual = analysis.get("actual") or {}
        if (match.get("status_type") == "finished" and match.get("status_code") == 100
                and actual.get("status") == "finished" and actual.get("stats_available")
                and actual.get("totals")):
            connection.execute(
                """UPDATE performance_samples SET observed=?
                   WHERE match_id=? AND score=? AND created_at < ?""",
                (json.dumps(actual["totals"]), match.get("id"), actual.get("score"),
                 match.get("start_timestamp")),
            )

    def _record_versions(self, connection, match_id, now, kickoff, version, summary):
        """Keep the latest genuine pre-match forecast per engine and fixture."""
        probabilities = summary.get("probabilities") or {}
        ensemble = summary.get("ensemble") or {}
        names = ("home", "draw", "away")
        base = [probabilities["winner"][k] for k in names]
        for role, label, source in (("base", version, probabilities),
                                    ("candidate", ensemble.get("version"), ensemble)):
            if not label or (role == "candidate" and source.get("models") == 0):
                continue
            winner = source.get("winner") or {}
            trio = [winner.get(k) for k in names]
            if not all(type(v) in (float, int) for v in trio) or not self._valid_probs(trio):
                continue
            payload = dict(p=trio)
            if role == "base":
                payload.update(predicted=(summary.get("totals") or {}).get("mean") or {},
                               markets=probabilities.get("over_under") or {})
            else:
                # Retain the exact baseline even if a later run has no candidate.
                payload.update(base=base, base_version=version)
            connection.execute(
                """INSERT INTO performance_versions VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(match_id, role, version) DO UPDATE SET
                       created_at=excluded.created_at, kickoff=excluded.kickoff,
                       payload=excluded.payload
                   WHERE excluded.created_at >= performance_versions.created_at""",
                (match_id, role, str(label), now, kickoff, json.dumps(payload)),
            )

    def performance(self):
        """Una fila por previa. No deducir predicciones de simulaciones posteriores."""
        with self._connection() as connection:
            rows = connection.execute("""
                SELECT p.*, s.version, s.forecast, s.score, s.observed,
                       a.prob_home AS ah, a.prob_draw AS ad, a.prob_away AS aa,
                       a.regulation_home AS rh, a.regulation_away AS ra, a.variant,
                       m.payload AS event
                FROM prematch_predictions p
                LEFT JOIN performance_samples s ON s.match_id=p.match_id AND s.created_at=p.created_at
                LEFT JOIN prematch_alternatives a ON a.match_id=p.match_id AND a.created_at=p.created_at
                LEFT JOIN matches m ON m.id=p.match_id
                WHERE p.created_at < p.start_timestamp ORDER BY p.start_timestamp, p.match_id
            """).fetchall()
            versions = {}
            for entry in connection.execute(
                    "SELECT * FROM performance_versions WHERE created_at < kickoff ORDER BY created_at"):
                versions.setdefault(entry["match_id"], []).append(dict(
                    role=entry["role"], version=entry["version"], created=entry["created_at"],
                    **json.loads(entry["payload"])))
            simulated = connection.execute("SELECT COUNT(DISTINCT match_id) FROM predictions").fetchone()[0]
        items = []
        for r in rows:
            probs = [r[k] for k in ("prob_home", "prob_draw", "prob_away")]
            if None in probs or not self._valid_probs(probs):
                continue
            match = json.loads(r["event"] or "{}")
            score = _score_parts(r["score"])
            if r["rh"] is not None and r["ra"] is not None:
                score = (r["rh"], r["ra"])
            if match.get("status_type") == "finished":
                if r["created_at"] >= (match.get("start_timestamp") or r["start_timestamp"]):
                    continue
                normal = match.get("regulation_score")
                if isinstance(normal, list) and len(normal) == 2 and all(type(x) is int and x >= 0 for x in normal):
                    score = tuple(normal)
                elif match.get("status_code") == 100 and self._match_score(match):
                    score = _score_parts(self._match_score(match))
            alt = [r["ah"], r["ad"], r["aa"]]
            totals = json.loads(r["forecast"] or "{}")
            actual = json.loads(r["observed"] or "{}")
            if None not in score:
                actual["goals"] = sum(score)
                if r["expected_goals"] is not None:
                    totals["goals"] = r["expected_goals"]
            items.append(dict(
                id=r["match_id"], kickoff=r["start_timestamp"], league=r["tournament"] or "Sin competición",
                version=r["version"] or "Sin versión", p=probs,
                alt=alt if None not in alt and self._valid_probs(alt) else None,
                score=list(score) if None not in score else None,
                predicted=totals, actual=actual,
                versions=[v for v in versions.get(r["match_id"], ())
                          if v["created"] < (match.get("start_timestamp") or r["start_timestamp"])],
                created=r["created_at"],
                teams=[(match.get(side + "_team") or {}).get("name") for side in ("home", "away")],
            ))
        return dict(items=items, simulated=simulated)

    def latest_predictions(
        self, match_ids: Optional[Sequence[int]] = None
    ) -> Dict[int, Dict[str, Any]]:
        clauses = ""
        params: List[Any] = []
        if match_ids:
            placeholders = ",".join("?" for _ in match_ids)
            clauses = f"WHERE match_id IN ({placeholders})"
            params = [int(item) for item in match_ids]
        with self._connection() as connection:
            rows = connection.execute(
                f"""
                SELECT * FROM predictions {clauses}
                ORDER BY created_at DESC, id DESC
                """,
                params,
            ).fetchall()
        result: Dict[int, Dict[str, Any]] = {}
        for row in rows:
            item = dict(row)
            item.pop("payload", None)
            result.setdefault(int(item["match_id"]), item)
        return result

    def pending_results(self) -> List[int]:
        """Reservar un lote pequeño, rotando los encuentros aún sin resultado."""
        now = time.time()
        with self._write_lock, self._connection() as connection:
            rows = connection.execute(
                """
                SELECT p.match_id FROM prematch_predictions p
                WHERE p.start_timestamp <= ? AND p.checked_at < ?
                AND NOT EXISTS (
                    SELECT 1 FROM predictions r WHERE r.match_id = p.match_id
                    AND r.actual_status = 'finished'
                    AND r.actual_home IS NOT NULL AND r.actual_away IS NOT NULL
                )
                ORDER BY p.checked_at, p.start_timestamp DESC LIMIT 8
                """,
                (now, now - 60),
            ).fetchall()
            ids = [r["match_id"] for r in rows]
            connection.executemany(
                "UPDATE prematch_predictions SET checked_at=? WHERE match_id=?",
                [(now, key) for key in ids],
            )
        return ids

    def list_predictions(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM predictions
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item.pop("payload", None)
            result.append(item)
        return result

    def latest_prediction_payload(self, match_id: int) -> Optional[Dict[str, Any]]:
        """Resumen completo de la predicción más reciente de un partido."""
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT payload FROM predictions
                WHERE match_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (int(match_id),),
            ).fetchone()
        if not row:
            return None
        try:
            payload = json.loads(row["payload"] or "{}")
        except (TypeError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    @staticmethod
    def _valid_probs(probs: Sequence[float]) -> bool:
        # La simulación redondea las tres probabilidades a cuatro decimales.
        return all(0 <= p <= 1 for p in probs) and abs(sum(probs) - 1) <= 0.0002

    def accuracy(self) -> Dict[str, Any]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT match_id, prob_home, prob_draw, prob_away, tournament,
                       expected_goals, actual_home, actual_away, actual_score
                FROM predictions
                WHERE actual_home IS NOT NULL AND actual_away IS NOT NULL
                  AND actual_status = 'finished'
                ORDER BY created_at DESC, id DESC
                """
            ).fetchall()
            snapshots = connection.execute("SELECT * FROM prematch_predictions").fetchall()
            pairs = connection.execute(
                """SELECT p.*, a.variant, a.prob_home AS alt_home, a.prob_draw AS alt_draw,
                          a.prob_away AS alt_away, a.regulation_home AS actual_home,
                          a.regulation_away AS actual_away
                   FROM prematch_predictions p JOIN prematch_alternatives a
                   ON p.match_id=a.match_id AND p.created_at=a.created_at
                   WHERE a.regulation_home IS NOT NULL AND a.regulation_away IS NOT NULL"""
            ).fetchall()
        results = {}
        for row in rows:
            results.setdefault(row["match_id"], row)
        previous = [
            {**dict(results[r["match_id"]]), **dict(r)}
            for r in snapshots if r["match_id"] in results
        ]
        metrics = self._accuracy_rows(rows)
        metrics["prematch"] = self._accuracy_rows(previous)
        if pairs:
            baseline = [dict(r, actual_score=self._match_score({
                "home_score": r["actual_home"], "away_score": r["actual_away"]
            })) for r in pairs]
            alternative = [dict(r, prob_home=r["alt_home"], prob_draw=r["alt_draw"],
                                prob_away=r["alt_away"]) for r in baseline]
            metrics["paired"] = {}
            for key, subset in (("base", baseline), ("preview", alternative)):
                result = self._accuracy_rows(subset)
                metrics["paired"][key] = {k: result[k] for k in
                    ("total", "correct", "accuracy", "brier", "log_loss")}
        return metrics

    @staticmethod
    def _accuracy_rows(rows: Iterable[Any]) -> Dict[str, Any]:
        seen = set()
        forecasts, outcomes = [], []
        total = 0
        correct = 0
        brier_sum = 0.0
        log_loss_sum = 0.0
        goal_error_sum = 0.0
        goal_count = 0
        by_tournament: Dict[str, Dict[str, Any]] = {}
        for row in rows:
            if row["match_id"] in seen:
                continue
            probs = [
                float(row["prob_home"] or 0.0),
                float(row["prob_draw"] or 0.0),
                float(row["prob_away"] or 0.0),
            ]
            if not HistoryStore._valid_probs(probs):
                continue
            actual_side = _side_from_score(row["actual_score"])
            if actual_side is None:
                continue
            seen.add(row["match_id"])
            total += 1
            norm = sum(probs)
            probs = [p / norm for p in probs]
            actual_index = {"home": 0, "draw": 1, "away": 2}[actual_side]
            forecasts.append(probs)
            outcomes.append(actual_index)
            predicted_index = max(range(3), key=lambda index: probs[index])
            hit = predicted_index == actual_index
            correct += int(hit)
            brier_sum += sum(
                (probability - (1.0 if index == actual_index else 0.0)) ** 2
                for index, probability in enumerate(probs)
            )
            log_loss_sum += -math.log(max(1e-15, probs[actual_index]))
            actual_home = int(row["actual_home"])
            actual_away = int(row["actual_away"])
            expected_goals = float(row["expected_goals"] or 0.0)
            goal_error_sum += abs(expected_goals - (actual_home + actual_away))
            goal_count += 1
            tournament = str(row["tournament"] or "Sin competición")
            bucket = by_tournament.setdefault(
                tournament, {"total": 0, "correct": 0}
            )
            bucket["total"] += 1
            bucket["correct"] += int(hit)
        by_list = [
            {
                "tournament": name,
                "total": data["total"],
                "accuracy": data["correct"] / data["total"]
                if data["total"]
                else 0.0,
            }
            for name, data in sorted(
                by_tournament.items(), key=lambda item: (-item[1]["total"], item[0])
            )
        ]
        return {
            "total": total,
            "correct": correct,
            "accuracy": correct / total if total else 0.0,
            "brier": brier_sum / total if total else 0.0,
            "log_loss": log_loss_sum / total if total else 0.0,
            "goal_mae": goal_error_sum / goal_count if goal_count else 0.0,
            "by_tournament": by_list,
            "calibration": calibration(forecasts, outcomes) if total else {},
        }

    def count_predictions(self) -> int:
        with self._connection() as connection:
            row = connection.execute("SELECT COUNT(*) AS n FROM predictions").fetchone()
        return int(row["n"]) if row else 0

    def clear(self) -> None:
        with self._write_lock, self._connection() as connection:
            connection.execute("DELETE FROM analyses")
            connection.execute("DELETE FROM offline_days")
            connection.execute("DELETE FROM scouting")
            connection.execute("DELETE FROM performance_versions")
            connection.execute("DELETE FROM performance_samples")
            connection.execute("DELETE FROM prematch_alternatives")
            connection.execute("DELETE FROM prematch_predictions")
            connection.execute("DELETE FROM predictions")
            connection.execute("DELETE FROM matches")

    def recent_days(self, limit: int = 30) -> List[str]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT day FROM matches WHERE day IS NOT NULL AND day != ''
                ORDER BY day DESC LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [str(row["day"]) for row in rows]



