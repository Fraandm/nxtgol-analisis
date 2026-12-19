"""Counterfactual Poisson engine. No writes to the prediction journal."""

from math import exp, isfinite
from itertools import accumulate


def _number(value, lower, upper):
    if type(value) not in (int, float) or not lower <= value <= upper or not isfinite(value):
        raise ValueError(f"Se esperaba un valor entre {lower} y {upper}.")
    return value


def _pmf(rate):
    result = [exp(-rate)]
    for i in range(1, 100):
        result.append(result[-1] * rate / i)
        if i > rate and result[-1] < 1e-15:
            break
    return result


def _period(home, away, line):
    result = [0., 0., 0.]
    combined = [0., 0., 0.]
    both = 0.
    visitors = _pmf(away)
    for h, ph in enumerate(_pmf(home)):
        for a, pa in enumerate(visitors):
            mass = ph * pa
            index = 0 if h > a else 1 if h == a else 2
            result[index] += mass
            if h + a > line:
                combined[index] += mass
                if h and a:
                    both += mass
    goals = _pmf(home + away)
    cdf = list(accumulate(goals))
    intervals = []
    for alpha in (.25, .1, .025):
        intervals.append([next(i for i, v in enumerate(cdf) if v >= p)
                          for p in (alpha, 1 - alpha)])
    return dict(rates=[home, away], winner=result, combined=combined, both=both,
                distribution=goals[:11] + [sum(goals[11:])], intervals=intervals)


def _rates(base, settings):
    event, side = settings.get("event", "none"), settings.get("side", 0)
    if event not in ("none", "red", "injury", "lineup") or type(side) is not int or side not in (0, 1):
        raise ValueError("Evento o equipo desconocido.")
    minute = _number(settings.get("minute", 0), 0, 90)
    impact = _number(settings.get("impact", 0), -80, 80) / 100
    share = _number(settings.get("share", 45), 20, 80) / 100
    pace = _number(settings.get("pace", 100), 50, 150) / 100
    factors = [0., 0.]
    if event != "none":
        factors[side] = impact
        if event == "red":
            factors[1-side] = -impact / 2
    return [[v * pace * weight * (1 + factors[i] * max(0, min(1, (end-minute)/45)))
             for i, v in enumerate(base)] for end, weight in ((45, share), (90, 1-share))]


def _simulate(base, settings, line):
    halves = _rates(base, settings)
    rates = list(map(sum, zip(*halves)))
    full = _period(*rates, line)
    drivers = {}
    # One-at-a-time effects on the home win probability, in percentage points.
    for key in ("home", "away", "pace", "event", "share"):
        other = settings.copy()
        alt = list(base)
        if key in ("home", "away"):
            alt[int(key == "away")] *= .9
        else:
            other.pop(key, None)
        changed = _period(*map(sum, zip(*_rates(alt, other))), line)
        drivers[key] = (changed["winner"][0] - full["winner"][0]) * 100
    return dict(periods=[full] + [_period(*v, line) for v in halves],
                drivers=sorted(drivers.items(), key=lambda kv: -abs(kv[1])))


def compare(payload):
    """Compare neutral, A and B. All rates are pre-match full-time estimates."""
    if not isinstance(payload, dict):
        raise ValueError("Parámetros no válidos.")
    base = [_number(payload.get(k), 0, 10) for k in ("home", "away")]
    line = _number(payload.get("line", 2.5), .5, 9.5)
    configs = payload.get("configs")
    if not isinstance(configs, list) or len(configs) != 2 or not all(isinstance(x, dict) for x in configs):
        raise ValueError("Configura dos escenarios.")
    return {"cases": [_simulate(base, settings, line) for settings in [{}, *configs]]}
