"""Seguimiento bajo demanda, con caché de 20 segundos y sin escribir pronósticos."""
import json
import math
import time
from collections import OrderedDict
from threading import Lock

from . import endpoints, form
from .exceptions import SofaScoreError

# Medias de los 2453 partidos de training/data/dataset.jsonl hasta el 07/11/2026.
_DEFAULTS = {"shots": 26.0163, "corners": 9.5899, "fouls": 23.4089}
_KEYS = tuple(_DEFAULTS)
_cache = OrderedDict()
_lock = Lock()


def prior(store, event_id, kickoff):
    if not store or not kickoff:
        return {}
    with store._connection() as db:
        row = db.execute("""
          SELECT p.prob_home, p.prob_draw, p.prob_away, p.expected_goals, s.forecast
          FROM prematch_predictions p LEFT JOIN performance_samples s
          ON p.match_id=s.match_id AND p.created_at=s.created_at
          WHERE p.match_id=? AND p.created_at < MIN(p.start_timestamp,?)
        """, (event_id, kickoff)).fetchone()
    if not row:
        return {}
    return dict(p=list(row[:3]), goals=row[3], totals=json.loads(row[4] or "{}"))


def _poisson(rate):
    p = [math.exp(-rate)]
    for k in range(1, 30):
        p.append(p[-1] * rate / k)
    return p


def project(point, history, baseline):
    """Ritmo regularizado por 30 minutos de previa. Presión aproximada por tiros y córneres."""
    minute = point["minute"]
    recent = next((r for r in history if 0 < minute - r["minute"] <= 10), None)
    rates = {}
    for key in _KEYS:
        value = point["totals"].get(key)
        if value is None:
            continue
        initial = baseline.get("totals", {}).get(key)
        if initial is None:
            initial = _DEFAULTS[key]
        rate = (value + initial / 3) / (max(0, minute) + 30)
        if recent and recent["totals"].get(key) is not None:
            elapsed = minute - recent["minute"]
            rate = (rate * 20 + max(0, value - recent["totals"][key])) / (20 + elapsed)
        rates[key] = round(value + max(0, 90 - minute) * rate, 2)
    point["projected"] = rates
    pressure = None
    if recent and None not in point["attack"] + recent["attack"]:
        change = [max(0, a-b) for a, b in zip(point["attack"], recent["attack"])]
        pressure = [round(v*10 / (minute-recent["minute"]), 1) for v in change]
    point["pressure"] = pressure
    point["window"] = minute - recent["minute"] if recent else 0
    p = baseline.get("p") or [.38, .24, .38]
    share = min(.87, max(.13, p[0] + p[1]/2))
    drive = math.tanh((pressure[0]-pressure[1])/6) if pressure else 0
    cards = (point["reds"][1] or 0) - (point["reds"][0] or 0)
    adjustment = max(-1, min(1, .28*cards + .25*drive))
    total = min(7, max(.1, baseline.get("goals") or 2.5)) * max(0, 90-minute)/90
    home = _poisson(total * share * math.exp(adjustment))
    away = _poisson(total * (1-share) * math.exp(-adjustment))
    diff = point["score"][0] - point["score"][1]
    result = [0., 0., 0.]
    for i, h in enumerate(home):
        for j, a in enumerate(away):
            d = diff+i-j
            result[0 if d > 0 else 2 if d < 0 else 1] += h*a
    point["p"] = [x/sum(result) for x in result]
    point["shift"] = max(abs(a-b) for a,b in zip(point["p"], recent["p"])) if recent else 0
    return point


def snapshot(service, event_id):
    if event_id <= 0:
        raise ValueError("Partido inválido")
    key = (service, event_id)
    with _lock:
        cached = _cache.get(key)
        if cached and time.monotonic()-cached[0] < 20:
            return cached[1]
    match = service.extractor.get_match(event_id)["match"]
    score = [match.get(k+"_score") for k in ("home", "away")]
    if None in score or not form.is_live_status(match.get("status_type")):
        return {"ended": True, "points": []}
    try:
        stats = service.extractor.client.get_json(endpoints.event_statistics(event_id), ttl=20)
    except SofaScoreError:
        stats = None
    actual = form.build_actual_block(match, stats)
    attack, reds = [], []
    for side in ("home", "away"):
        row = actual[side]
        shots, corners = row.get("shots"), row.get("corners")
        attack.append(None if shots is None else shots + .5*(corners or 0))
        reds.append(row.get("red_cards"))
    point = dict(minute=int(actual["minute"]), totals=actual["totals"], score=score,
                 attack=attack, reds=reds)
    baseline = prior(service.storage, event_id, match.get("start_timestamp"))
    with _lock:
        previous = _cache.get(key, (None, {}))[1]
        points = [x for x in previous.get("points", []) if x["minute"] < point["minute"]]
        points.append(project(point, points, baseline))
        output = dict(points=points, baseline=baseline)
        _cache[key] = time.monotonic(), output
        _cache.move_to_end(key)
        if len(_cache) > 32:
            _cache.popitem(last=False)
        return output
