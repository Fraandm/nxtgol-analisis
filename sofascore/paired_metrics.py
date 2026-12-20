"""Fixture-level comparison of the forecasts recorded in the same simulation."""

import math
import random
from collections import defaultdict
from statistics import mean


_METRICS = ("accuracy", "brier", "log_loss", "draw_bias")
_MIN_FIXTURES = 30
_MIN_DAYS = 10
_BOOTSTRAP_DRAWS = 2000


def _probabilities(values):
    if (not isinstance(values, (list, tuple)) or len(values) != 3
            or not all(type(value) in (int, float) and 0 <= value <= 1 for value in values)):
        return None
    total = sum(values)
    if abs(total - 1) > 0.0002:
        return None
    return tuple(value / total for value in values)


def _outcome(score):
    if (isinstance(score, (list, tuple)) and len(score) == 2
            and all(type(goals) is int and goals >= 0 for goals in score)):
        home, away = score
        return 0 if home > away else 2 if away > home else 1
    return None


def _evaluate(p, outcome):
    return (
        int(p.index(max(p)) == outcome),
        sum((value - (index == outcome)) ** 2 for index, value in enumerate(p)),
        -math.log(max(1e-15, p[outcome])),
        p[1] - (outcome == 1),
    )


def _accuracy_interval(days, verified):
    if verified < _MIN_FIXTURES or len(days) < _MIN_DAYS:
        return None
    # Resample whole UTC days and keep fixture weighting in each replicate.
    blocks = [(sum(days[day]), len(days[day])) for day in sorted(days)]
    rng = random.Random(0)
    estimates = []
    for _ in range(_BOOTSTRAP_DRAWS):
        sample = rng.choices(blocks, k=len(blocks))
        estimates.append(sum(hits for hits, _ in sample) / sum(size for _, size in sample))
    estimates.sort()
    return [estimates[int(q * (len(estimates) - 1))] for q in (0.025, 0.975)]


def _outcome_breakdown(verified_rows):
    """Separate probability mass from top picks on the same verified fixtures."""
    if not verified_rows:
        return []
    result = []
    for index in range(3):
        observed = sum(row[2] == index for row in verified_rows)
        entry = dict(observed=observed)
        for label, column in (("base", 3), ("candidate", 4)):
            probabilities = [row[column] for row in verified_rows]
            picks = [p.index(max(p)) == index for p in probabilities]
            expected = mean(p[index] for p in probabilities)
            entry[label] = dict(
                probability=expected,
                bias=expected - observed / len(verified_rows),
                picks=sum(picks),
                hits=sum(pick and row[2] == index for pick, row in zip(picks, verified_rows)),
            )
        result.append(entry)
    return result


def summarize(items):
    """Summarize only fixtures with both forecasts for each ordered version pair."""
    pairs = defaultdict(dict)
    for row in items:
        kickoff = row.get("kickoff")
        match_id = row.get("id")
        if match_id is None or type(kickoff) not in (int, float) or not math.isfinite(kickoff):
            continue
        outcome = _outcome(row.get("score"))
        for forecast in row.get("versions", ()):
            base_version, version = forecast.get("base_version"), forecast.get("version")
            created = forecast.get("created")
            if (forecast.get("role") != "candidate" or forecast.get("models") == 0
                    or not all(isinstance(label, str) and label for label in (base_version, version))
                    or type(created) not in (int, float)
                    or not math.isfinite(created) or created >= kickoff):
                continue
            base = _probabilities(forecast.get("base"))
            candidate = _probabilities(forecast.get("p"))
            if base is None or candidate is None:
                continue
            fixtures = pairs[base_version, version]
            prior = fixtures.get(match_id)
            if (prior is None or created > prior[0]
                    or (created == prior[0] and outcome is not None and prior[2] is None)):
                fixtures[match_id] = (created, math.floor(kickoff / 86400), outcome, base, candidate)

    result = []
    for (base_version, version), fixtures in sorted(pairs.items()):
        base_scores, candidate_scores = [], []
        days = defaultdict(list)
        verified_rows = [row for row in fixtures.values() if row[2] is not None]
        for _, day, outcome, base, candidate in verified_rows:
            base_scores.append(_evaluate(base, outcome))
            candidate_scores.append(_evaluate(candidate, outcome))
            days[day].append(candidate_scores[-1][0] - base_scores[-1][0])

        verified = len(base_scores)
        base = _averages(base_scores)
        candidate = _averages(candidate_scores)
        result.append(dict(
            base_version=base_version, version=version, total=len(fixtures),
            verified=verified, pending=len(fixtures) - verified, verified_days=len(days),
            outcomes=_outcome_breakdown(verified_rows),
            base=base, candidate=candidate,
            delta={key: candidate[key] - base[key] if verified else None for key in _METRICS},
            accuracy_delta_ci95=_accuracy_interval(days, verified),
        ))
    return result


def _averages(scores):
    if not scores:
        return dict.fromkeys(_METRICS)
    return dict(zip(_METRICS, map(mean, zip(*scores))))
