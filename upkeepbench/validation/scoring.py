"""Brier losses on exactly paired rows, with equal weights for the declared roots."""

from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction

from ..analysis.paired import MIN_ROOTS, _inference
from .records import ENDPOINTS, PUBLIC, REPORT, commitment, coverage, match, seal

COUNTS = ("known", "positive", "known_first", "known_full", "paired", "paired_positive", "paired_roots")
SCORES = ("first_brier", "full_brier", "baseline_brier", "weighted_rate", "delta")


def exclusion(target, receipt, row):
    if target != "any":
        return "secondary_endpoint"
    if receipt["kind"] == "constructed":
        return "constructed"
    if not receipt["independence_declared"]:
        return "independence_not_declared"
    if row["paired_roots"] < MIN_ROOTS:
        return "too_few_roots"
    if row["paired"] != receipt["events"]:
        return "incomplete_coverage"
    if row["paired_positive"] in (0, row["paired"]):
        return "one_outcome_class"
    return None


def _estimate(roots, key):
    return float(sum(Fraction(r[key], r["count"]) for r in roots.values()) / len(roots))


def _score(target, predictions, observations, receipt):
    counts = Counter()
    observed = defaultdict(Counter)
    bounds = defaultdict(Counter)
    baseline = Fraction(str(receipt["baseline"][target]))
    for row in predictions:
        y = observations.get(row["event"], {}).get(target)
        if y is not None:
            counts["known"] += 1
            counts["positive"] += y
            for arm in ("first", "full"):
                counts["known_" + arm] += row[arm] is not None
        if coverage(row) != "both":
            continue

        first = Fraction(str(row["first"][target]))
        full = Fraction(str(row["full"][target]))
        group = row["root"]
        if y is not None:
            counts["paired"] += 1
            counts["paired_positive"] += y
            bucket = observed[group]
            bucket["count"] += 1
            bucket["weighted_rate"] += y
            bucket["first_brier"] += (first - y) ** 2
            bucket["full_brier"] += (full - y) ** 2
            bucket["baseline_brier"] += (baseline - y) ** 2

        # Each possible label applies to both forecasts for this event.
        options = (0, 1) if y is None else (y,)
        differences = [(first - k) ** 2 - (full - k) ** 2 for k in options]
        possible = bounds[group]
        possible["count"] += 1
        possible["low"] += min(differences)
        possible["high"] += max(differences)

    counts["paired_roots"] = len(observed)
    result = {key: counts[key] for key in COUNTS}
    for root in observed.values():
        root["delta"] = root["first_brier"] - root["full_brier"]
    for key in SCORES:
        result[key] = _estimate(observed, key) if observed else None
    result["bounds"] = [_estimate(bounds, k) for k in ("low", "high")] if bounds else None

    reason = exclusion(target, receipt, result)
    interval = None
    if reason is None:
        deltas = {name: r["delta"] / r["count"] for name, r in observed.items()}
        info = _inference(deltas, "declared_in_frozen_plan", seed=2200)
        reason, interval = info["reason"], info["interval"]
    result["inference"] = {"reason": reason, "interval": interval}
    return result


def evaluate(plan, outcomes, *, receipt, nonce):
    """Reopen the frozen predictions and return aggregate results only."""
    labels, states, link = match(plan, outcomes, receipt, nonce)
    rows = sorted(plan["predictions"], key=lambda r: r["event"])
    return seal(
        {
            **{k: receipt[k] for k in PUBLIC},
            "schema": REPORT,
            "freeze_sha256": receipt["sha256"],
            "outcome_sha256": link,
            "evidence_commitment": commitment(nonce, "adjudication", outcomes["evidence_sha256"]),
            "review_required": True,
            "coverage": {**receipt["coverage"], **states},
            "endpoints": {k: _score(k, rows, labels, receipt) for k in ENDPOINTS},
        }
    )
