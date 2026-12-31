"""Audit the internal consistency of an aggregate handoff without opening private records."""

from __future__ import annotations

from ..intake.manifest import canonical
from .records import (
    COVERAGE,
    ENDPOINTS,
    PUBLIC,
    RECEIPT,
    REPORT,
    STATUS,
    TARGETS,
    check_hash,
    digest,
    fields,
    metadata,
    number,
    require,
)
from .scoring import COUNTS, SCORES, evaluate, exclusion


def _count(value, low=0, high=None):
    require(type(value) is int and low <= value and (high is None or value <= high), "invalid count")


def _subset(roots, size, all_roots, total):
    # Every missing root would require at least one omitted event.
    _count(roots, max(int(size > 0), all_roots - (total - size)), min(size, all_roots))


def _sealed(data):
    check_hash(data["sha256"])
    expected = digest({k: v for k, v in data.items() if k != "sha256"})
    require(data["sha256"] == expected, "public digest mismatch")


def _close(left, right):
    require(abs(left - right) <= 2e-12, "inconsistent aggregate score")


def _range(value):
    require(type(value) is list and len(value) == 2, "expected a two-sided range")
    for x in value:
        number(x, -1, 1)
    require(value[0] <= value[1], "reversed range")


def _coverage(report, receipt):
    fields(receipt, ("schema", *PUBLIC, "predictions_sha256", "coverage", "sha256"))
    fields(
        report,
        (
            "schema",
            *PUBLIC,
            "coverage",
            "endpoints",
            "review_required",
            "freeze_sha256",
            "outcome_sha256",
            "sha256",
        ),
    )
    require(receipt["schema"] == RECEIPT and report["schema"] == REPORT, "different public schema")
    require(report["review_required"] is True, "missing review requirement")
    metadata(receipt)
    for key in PUBLIC:
        require(canonical(receipt[key]) == canonical(report[key]), "summary does not match forecast")
    _count(report["events"], 1)
    _count(report["roots"], 1, report["events"])
    require(type(receipt["independence_declared"]) is bool, "invalid review status")
    if receipt["kind"] == "constructed":
        require(not receipt["independence_declared"], "constructed review claim")
    check_hash(receipt["predictions_sha256"])
    check_hash(report["outcome_sha256"])
    _sealed(receipt)
    require(receipt["sha256"] == report["freeze_sha256"], "wrong public forecast receipt")
    cov = report["coverage"]
    fields(receipt["coverage"], (*COVERAGE, "both_roots"))
    fields(cov, (*COVERAGE, "both_roots", *STATUS))
    for value in cov.values():
        _count(value)
    for name, count in receipt["coverage"].items():
        _count(count)
        require(cov[name] == count, "prediction coverage changed")
    for keys in (COVERAGE, STATUS):
        require(sum(cov[k] for k in keys) == report["events"], "coverage counts disagree")
    _subset(cov["both_roots"], cov["both"], report["roots"], report["events"])


def _endpoint(target, row, doc):
    fields(row, (*COUNTS, *SCORES, "bounds", "inference"))
    for key in COUNTS:
        _count(row[key])
    c = doc["coverage"]
    n, p = row["paired"], row["paired_positive"]
    total, positive = row["known"], row["positive"]
    _count(total, c["complete"], c["complete"] + c["partial"] + c["lost"])
    _count(total - positive, 0, c["complete"] + c["partial"])
    _count(n, 0, c["both"])
    _count(p, 0, min(n, positive))
    _count(n - p, 0, total - positive)
    _subset(row["paired_roots"], n, c["both_roots"], c["both"])
    unmatched = total - n
    for arm in ("first", "full"):
        extra = row["known_" + arm] - n
        _count(extra, 0, c[arm + "_only"])
        unmatched -= extra
    _count(unmatched, 0, c["neither"])

    if n:
        for key in SCORES:
            number(row[key], -1 if key == "delta" else 0)
        _close(row["delta"], row["first_brier"] - row["full_brier"])
        mean = row["weighted_rate"]
        if p in (0, n) or row["paired_roots"] in (1, n):
            _close(mean, p / n)
        else:
            require(0 < mean < 1, "inconsistent event rate")
        baseline = doc["baseline"][target]
        _close(row["baseline_brier"], baseline**2 + mean * (1 - 2 * baseline))
    else:
        require(all(row[k] is None for k in SCORES), "score without a matched event")

    if c["both"]:
        _range(row["bounds"])
        if n == c["both"]:
            for value in row["bounds"]:
                _close(value, row["delta"])
    else:
        require(row["bounds"] is None, "bounds without common predictions")

    info = row["inference"]
    fields(info, ("reason", "interval"))
    reason = exclusion(target, doc, row)
    if reason is None and info["reason"] == "independence_declared":
        _range(info["interval"])
    else:
        require(
            info["reason"] == (reason or "constant_root_deltas") and info["interval"] is None,
            "unsupported inference",
        )


def check_summary(report, *, receipt):
    """Check the public arithmetic and commitments. Authenticity and independence require review."""
    _coverage(report, receipt)
    endpoints = report["endpoints"]
    fields(endpoints, ENDPOINTS)
    for target, row in endpoints.items():
        _endpoint(target, row, report)
    composite = endpoints["any"]
    for count, pos in (("known", "positive"), ("paired", "paired_positive")):
        parts = [endpoints[t][pos] for t in TARGETS]
        _count(composite[pos], max(parts), sum(parts))
        negatives = [endpoints[t][count] - endpoints[t][pos] for t in TARGETS]
        _count(composite[count] - composite[pos], 0, min(report["coverage"]["complete"], *negatives))
    c = report["coverage"]
    observed = sum(endpoints[t]["known"] for t in TARGETS)
    _count(
        observed, 3 * c["complete"] + c["partial"], 3 * c["complete"] + 2 * (c["partial"] + c["lost"])
    )
    _sealed(report)
    return report


def verify(plan, outcomes, *, receipt, nonce, report):
    """Check both the public handoff and the private inputs on the custodian's machine."""
    check_summary(report, receipt=receipt)
    rebuilt = evaluate(plan, outcomes, receipt=receipt, nonce=nonce)
    require(canonical(report) == canonical(rebuilt), "summary differs from the local records")
    return rebuilt
