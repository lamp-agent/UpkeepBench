"""Closed input schemas for one prediction cutoff and a fixed follow-up window."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from hashlib import sha256

from .. import __version__
from ..intake.manifest import canonical
from ..release import current_protocol

PLAN = "upkeepbench.validation.predictions/1"
OUTCOMES = "upkeepbench.validation.outcomes/1"
RECEIPT = "upkeepbench.validation.freeze/1"
REPORT = "upkeepbench.validation.summary/1"
TARGETS = ("recurrence", "rollback", "rework")
ENDPOINTS = ("any", *TARGETS)
COVERAGE = ("neither", "first_only", "full_only", "both")
STATUS = ("complete", "partial", "lost", "unknown", "unreported")
META = ("kind", "benchmark_version", "protocol_id", "cohort_sha256", "horizon_days", "baseline")
PUBLIC = (*META, "events", "roots", "independence_declared")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fields(row, keys):
    require(type(row) is dict and set(row) == set(keys), "missing or unexpected fields")


def digest(data):
    return sha256(canonical(data)).hexdigest()


def check_hash(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "expected a SHA-256 digest")


def number(value, low=0, high=1):
    require(type(value) in (float, int) and low <= value <= high, "invalid numeric value")


def token(value):
    require(
        type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value), "invalid local token"
    )


def _date(value):
    require(
        type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "expected ISO date"
    )
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("invalid date") from None


def _end(plan):
    try:
        return _date(plan["cutoff"]) + timedelta(days=plan["horizon_days"])
    except OverflowError:
        raise ValueError("follow-up window outside supported dates") from None


def _check_window(plan, as_of):
    day = _date(as_of)
    require(day >= _end(plan), "follow-up horizon has not elapsed")
    if plan["kind"] == "followup":
        require(day <= datetime.now(timezone.utc).date(), "future follow-up review date")


def risks(row):
    fields(row, ENDPOINTS)
    for value in row.values():
        number(value)
    values = [Fraction(str(row[key])) for key in TARGETS]
    require(max(values) <= Fraction(str(row["any"])) <= sum(values), "incoherent composite probability")


def metadata(plan):
    require(plan["kind"] in ("constructed", "followup"), "unknown study kind")
    require(plan["benchmark_version"] == __version__, "different benchmark version")
    check_hash(plan["protocol_id"])
    require(plan["protocol_id"] == current_protocol(), "different benchmark protocol")
    check_hash(plan["cohort_sha256"])
    days = plan["horizon_days"]
    require(type(days) is int and 0 < days < date.max.toordinal(), "invalid horizon")
    risks(plan["baseline"])


def _evidence(value, kind):
    if kind == "constructed":
        require(value is None, "constructed examples cannot cite field evidence")
    else:
        check_hash(value)


def coverage(row):
    return COVERAGE[(row["first"] is not None) + 2 * (row["full"] is not None)]


def _index(rows):
    require(type(rows) is list, "expected a list of events")
    by_id = {}
    for row in rows:
        require(type(row) is dict, "invalid event")
        token(row.get("event"))
        require(row["event"] not in by_id, "repeated event")
        by_id[row["event"]] = row
    return dict(sorted(by_id.items()))


def seal(data):
    return {**data, "sha256": digest(data)}


def commitment(nonce, purpose, value):
    return digest([purpose, nonce, value]) if value is not None else None


def freeze(plan, *, nonce):
    """Bind a private prediction file and nonce to an aggregate public receipt."""
    fields(
        plan,
        (
            "schema",
            *META,
            "cutoff",
            "rules_sha256",
            "permission_sha256",
            "independence_review_sha256",
            "predictions",
        ),
    )
    require(plan["schema"] == PLAN, "different prediction schema")
    metadata(plan)
    _end(plan)
    check_hash(nonce)
    check_hash(plan["rules_sha256"])
    _evidence(plan["permission_sha256"], plan["kind"])
    reviewed = plan["independence_review_sha256"] is not None
    if reviewed:
        _evidence(plan["independence_review_sha256"], plan["kind"])

    rows = _index(plan["predictions"])
    require(rows, "empty cohort")
    counts = Counter()
    for row in rows.values():
        fields(row, ("event", "root", "first", "full"))
        token(row["root"])
        for arm in ("first", "full"):
            if row[arm] is not None:
                risks(row[arm])
        counts[coverage(row)] += 1
    paired = {r["root"] for r in rows.values() if coverage(r) == "both"}
    data = {key: plan[key] for key in META}
    return seal(
        {
            **data,
            "schema": RECEIPT,
            "baseline": dict(plan["baseline"]),
            "events": len(rows),
            "roots": len({r["root"] for r in rows.values()}),
            "independence_declared": reviewed,
            "permission_commitment": commitment(nonce, "permission", plan["permission_sha256"]),
            "review_commitment": commitment(nonce, "sampling", plan["independence_review_sha256"]),
            "coverage": {**{key: counts[key] for key in COVERAGE}, "both_roots": len(paired)},
            "predictions_sha256": digest([nonce, {**plan, "predictions": list(rows.values())}]),
        }
    )


def match(plan, outcomes, receipt, nonce):
    expected = freeze(plan, nonce=nonce)
    require(canonical(expected) == canonical(receipt), "prediction receipt mismatch")
    fields(outcomes, ("schema", "kind", "freeze_sha256", "as_of", "evidence_sha256", "observations"))
    require(
        outcomes["schema"] == OUTCOMES and outcomes["kind"] == plan["kind"], "different outcome source"
    )
    require(outcomes["freeze_sha256"] == expected["sha256"], "outcomes refer to another forecast")
    _check_window(plan, outcomes["as_of"])
    _evidence(outcomes["evidence_sha256"], plan["kind"])
    rows = _index(outcomes["observations"])
    require(rows.keys() <= {r["event"] for r in plan["predictions"]}, "unknown event")
    counts = Counter()
    labels = {}
    for key, row in rows.items():
        fields(row, ("event", "status", *TARGETS))
        values = [row[k] for k in TARGETS]
        require(all(v is None or type(v) is bool for v in values), "expected true, false or null")
        status = row["status"]
        missing = values.count(None)
        require(
            (status == "complete" and missing == 0)
            or (status == "partial" and 0 < missing < len(values))
            or (status == "lost" and missing and False not in values)
            or (status == "unknown" and missing == len(values)),
            "inconsistent observation status and labels",
        )
        counts[status] += 1
        labels[key] = {**row, "any": True if any(values) else None if missing else False}
    counts["unreported"] = receipt["events"] - len(rows)
    link = digest([nonce, {**outcomes, "observations": list(rows.values())}])
    return labels, {key: counts[key] for key in STATUS}, link
