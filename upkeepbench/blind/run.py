"""Private-side planning and reconciliation. No material is executed."""

from __future__ import annotations

import secrets
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import time_ns

from .. import intake
from ..intake.manifest import _label, canonical, read
from ..intake.receipts import _destinations, _receipt, _write
from .protocol import (
    BRANCHES,
    BUDGET,
    PLAN,
    RECORD,
    RULES_SHA256,
    SUMMARY,
    aggregate,
    check_pair,
    check_plan,
    digest,
    fields,
    fingerprint,
    integer,
)

PUBLIC_MANIFEST = "11733560224c369d0a9e9dcef11cf3a18fd50435a2176b2b9d59a0c523d91d79"
PUBLIC_MATERIALS = {
    "dba1d4a23ccb62a46e58d1b6e142fc7c014cb20a86c4b96383453eafaa93f175",
    "35db25e4154bf7a15c506208ceecf401b187aacd8ebd60d16b71a6d6b0b25044",
}


@dataclass(frozen=True)
class Files:
    manifest: Path
    materials: Path
    receipt: Path
    opening: Path
    plan: Path
    private_plan: Path


def _verify(files, mode):
    return intake.verify(
        files.manifest,
        files.materials,
        receipt=files.receipt,
        opening=files.opening,
        require_candidates=mode == "candidate",
    )


def _material(row, materials):
    # Ignore formatting, key order and a renamed top-level case label.
    # An opaque file still participates in intake's byte-level comparison.
    try:
        value = read(Path(materials) / (row["id"] + ".json"))
        if type(value) is dict and len(value) > 1:
            value.pop("id", None)
        return digest(value)
    except ValueError:
        return row["material_sha256"]


def _inventory(files, mode, entrant, reviewer):
    if mode not in ("candidate", "rehearsal"):
        raise ValueError("unknown run mode")
    original = _verify(files, mode)
    manifest, groups = intake.inspect(files.manifest, files.materials)
    if _receipt(manifest, groups, read(files.opening)["nonce"]) != original:
        raise ValueError("inventory changed while selecting cases")
    rows, custody = manifest["cases"], manifest["custody"]
    if mode == "rehearsal":
        if digest(manifest) != PUBLIC_MANIFEST:
            raise ValueError("rehearsal requires the two published examples")
        executor, split = "example-executor", "development"
    else:
        if custody is None or entrant not in custody["entrants"]:
            raise ValueError("entrant not included in the commitment")
        executor, split = custody["executor"], "candidate"
        occupied = {custody["custodian"], executor, *custody["entrants"]}
        occupied.update(row[key] for row in rows for key in ("owner", "author_team"))
        if reviewer in occupied:
            raise ValueError("reviewer overlaps a declared run or contributor role")
        development = PUBLIC_MATERIALS | {
            _material(row, files.materials) for row in rows if row["intent"] == "development"
        }
        if any(
            row["intent"] == "candidate" and _material(row, files.materials) in development
            for row in rows
        ):
            raise ValueError("development material cannot be submitted as a candidate")
    selected = [g["members"] for g in groups if g["split"] == split]
    return original["sha256"], selected, executor


def _plans(files, mode, protocol_id, entrant, reviewer, version_sha256, nonce, planned_ms):
    for value in (protocol_id, version_sha256, nonce):
        fingerprint(value)
    for party in (entrant, reviewer):
        _label(party)
    integer(planned_ms, 1)
    cohort, groups, executor = _inventory(files, mode, entrant, reviewer)
    common = {
        "mode": mode,
        "cohort_sha256": cohort,
        "protocol_id": protocol_id,
        "rules_sha256": RULES_SHA256,
        "budget": dict(BUDGET),
        "cases": sum(map(len, groups)),
        "groups": len(groups),
        "group_sizes": [list(pair) for pair in sorted(Counter(map(len, groups)).items())],
    }
    private = {
        "schema": "upkeepbench.blind.private/1",
        **common,
        "coverage": groups,
        "branches": list(BRANCHES),
        "version_sha256": version_sha256,
        "entrant": entrant,
        "executor": executor,
        "reviewer": reviewer,
        "nonce": nonce,
        "planned_ms": planned_ms,
    }
    public = check_plan({"schema": PLAN, **common, "plan_sha256": digest(private)})
    return private, public


def _unchanged(files, public):
    if _verify(files, public["mode"])["sha256"] != public["cohort_sha256"]:
        raise ValueError("intake commitment changed")


def plan(files, *, protocol_id, entrant, reviewer, version_sha256, mode="candidate"):
    """Publish only the salted commitment. Preserve the private plan under holder control."""
    _destinations(files.materials, files.private_plan, files.plan)
    private, public = _plans(
        files,
        mode,
        protocol_id,
        entrant,
        reviewer,
        version_sha256,
        secrets.token_hex(32),
        1 if mode == "rehearsal" else time_ns() // 1_000_000,
    )
    _unchanged(files, public)
    _write(files.private_plan, private, 0o600)
    _write(files.plan, public, 0o644)
    return public


def _open(files):
    public = check_plan(read(files.plan))
    data = read(files.private_plan)
    if type(data) is not dict or digest(data) != public["plan_sha256"]:
        raise ValueError("private plan differs from retained commitment")
    try:
        private, expected = _plans(
            files,
            public["mode"],
            public["protocol_id"],
            data["entrant"],
            data["reviewer"],
            data["version_sha256"],
            data["nonce"],
            data["planned_ms"],
        )
    except KeyError:
        raise ValueError("incomplete private plan") from None
    if canonical(expected) != canonical(public) or canonical(data) != canonical(private):
        raise ValueError("different inventory, coverage or run conditions")
    return private, public


def _record(path, private, role):
    data = read(path)
    fixed = {
        "schema": RECORD,
        "mode": private["mode"],
        "plan_sha256": digest(private),
        "version_sha256": private["version_sha256"],
        "role": role,
        "team": private[role],
    }
    fields(data, (*fixed, "started_ms", "finished_ms", "rows"))
    if any(data[k] != v for k, v in fixed.items()):
        raise ValueError("record has the wrong plan, version or declared role")
    integer(data["started_ms"])
    integer(data["finished_ms"])
    if not private["planned_ms"] < data["started_ms"] <= data["finished_ms"] <= time_ns() // 1_000_000:
        raise ValueError("ledger dates must follow plan registration and finish by the present")
    if type(data["rows"]) is not list:
        raise ValueError("expected a list of verdicts")
    data["rows"].sort(key=canonical)
    return data


def _rows(data, private):
    expected = {(key, b) for group in private["coverage"] for key in group for b in BRANCHES}
    rows, traces = {}, set()
    for row in data["rows"]:
        fields(
            row,
            ("case_id", "branch", "attempt", "trace_sha256", "first", "followup", "peer_harm", "cost"),
        )
        key, branch = _label(row["case_id"]), _label(row["branch"])
        integer(row["attempt"], 1)
        if row["attempt"] != 1 or (key, branch) not in expected:
            raise ValueError("unknown, repeated or unplanned attempt")
        expected.remove((key, branch))
        fingerprint(row["trace_sha256"])
        if row["trace_sha256"] in traces:
            raise ValueError("reused branch trace")
        traces.add(row["trace_sha256"])
        if any(type(row[k]) is not bool for k in ("first", "followup", "peer_harm")):
            raise ValueError("expected Boolean outcomes")
        fields(row["cost"], BUDGET)
        for amount in row["cost"].values():
            integer(amount)
        rows.setdefault(key, {})[branch] = row
    if expected:
        raise ValueError("missing planned branches")
    return rows


def _retain(files, public, record):
    path = Path(files.private_plan).with_name(f"first-{record['role']}-{public['plan_sha256']}.json")
    if not path.exists():
        _destinations(files.materials, path)
        _write(path, record, 0o600)
    if path.is_symlink() or canonical(read(path)) != canonical(record):
        raise ValueError("another ledger is already retained for this role and plan")


def reconcile(files, *, execution, review, out):
    """Retain each role's first matching ledger before assessing its outcomes."""
    private, public = _open(files)
    run = _record(execution, private, "executor")
    _retain(files, public, run)
    results = _rows(run, private)
    audit = _record(review, private, "reviewer")
    _retain(files, public, audit)
    reviewed = _rows(audit, private)
    if audit["started_ms"] < run["finished_ms"] or canonical(results) != canonical(reviewed):
        raise ValueError("review preceded completion or conflicts with execution")
    receipt = {
        **public,
        "schema": SUMMARY,
        "execution_sha256": digest([private["nonce"], run]),
        "review_sha256": digest([private["nonce"], audit]),
        **aggregate(private["coverage"], results),
    }
    receipt["summary_sha256"] = digest(receipt)
    check_pair(public, receipt)
    _unchanged(files, public)
    if canonical(read(files.plan)) != canonical(public) or canonical(
        read(files.private_plan)
    ) != canonical(private):
        raise ValueError("plan changed during reconciliation")
    _destinations(files.materials, out)
    _write(out, receipt, 0o644)
    return receipt
