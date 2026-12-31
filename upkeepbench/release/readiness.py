"""Check public evidence receipts without assigning trust to their contents."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import reproduction
from ..intake.plan import SPLITS
from ..intake.receipts import RECEIPT
from ..lab.catalog import hash_value
from ..lab.guest import parse
from .inventory import check

SCHEMA = "upkeepbench.release.packet/1"
CHECKS = {
    "reproduction": ("reproduction.json",),
    "unseen_evaluation": ("inventory.json", "plan.json", "evaluation.json"),
    "real_followup": ("forecast.json", "followup.json"),
    "documentation": ("review.json",),
}
REFERENCES = (
    "independent_execution",
    "custody_and_exposure",
    "rights_and_redaction",
    "outcome_review",
)
LIMIT = 1024 * 1024


def _require(value, message):
    if not value:
        raise ValueError(message)


def _digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _commitment(doc):
    _require(
        type(doc) is dict
        and set(doc) == {"schema", "sha256", "splits"}
        and doc["schema"] == RECEIPT
        and _digest(doc["sha256"])
        and type(doc["splits"]) is dict
        and set(doc["splits"]) == set(SPLITS),
        "invalid inventory receipt",
    )
    for label, counts in doc["splits"].items():
        _require(
            type(counts) is dict
            and set(counts) == {"groups", "cases"}
            and all(type(x) is int and x >= 0 for x in counts.values())
            and counts["groups"] <= counts["cases"]
            and bool(counts["groups"]) == bool(counts["cases"]),
            "invalid counts in the intake commitment",
        )
        _require(
            label != "blocked" or counts["groups"] == 0,
            "inventory still has blocked material",
        )
    return doc["splits"]["candidate"]


def _independent_run(items, inventory):
    doc = reproduction.verify(items["reproduction.json"])
    _require(
        doc["experiment"]["protocol_id"] == inventory["protocol_id"],
        "different reproduction protocol",
    )
    if doc["package_version"] != inventory["package_version"]:
        return "different_package_version"
    return "receipt_replayed"


def _evaluation(items, inventory):
    from ..blind import check_pair

    committed = items["inventory.json"]
    counts = _commitment(committed)
    result = check_pair(items["plan.json"], items["evaluation.json"])
    _require(
        result["cohort_sha256"] == committed["sha256"], "unmatched inventory commitment"
    )
    if result["mode"] != "candidate":
        return "rehearsal_only"
    _require(
        result["protocol_id"] == inventory["protocol_id"],
        "different evaluation protocol",
    )
    if not counts["cases"] or not committed["splits"]["development"]["groups"]:
        return "candidate_or_development_inventory_missing"
    _require(
        counts == {"cases": result["cases"], "groups": result["groups"]},
        "different held-out coverage",
    )
    return "candidate_summary_matched"


def _prospective(items, inventory):
    from ..validation import check_summary

    result = check_summary(items["followup.json"], receipt=items["forecast.json"])
    _require(
        result["protocol_id"] == inventory["protocol_id"],
        "different follow-up protocol",
    )
    _require(
        result["benchmark_version"] == inventory["package_version"],
        "different follow-up version",
    )
    if result["kind"] != "followup":
        return "constructed_example_only"
    if not result["endpoints"]["any"]["paired"]:
        return "no_observed_pairs"
    return "followup_summary_matched"


def _review(items, inventory):
    doc = items["review.json"]
    keys = {"schema", "protocol_id", "release_id", "receipts", "references"}
    _require(
        type(doc) is dict and set(doc) == keys and doc["schema"] == SCHEMA,
        "invalid review index",
    )
    for key in ("protocol_id", "release_id"):
        _require(doc[key] == inventory[key], "review index does not cover this release")
    records = {k: hash_value(v) for k, v in items.items() if k != "review.json"}
    _require(
        doc["receipts"] == records, "review index points to different receipt contents"
    )
    refs = doc["references"]
    _require(
        type(refs) is dict
        and set(refs) == set(REFERENCES)
        and all(_digest(value) for value in refs.values()),
        "expected digests of the separately retained review records",
    )
    return "references_linked"


VERIFIERS = {
    "reproduction": (_independent_run, "receipt_replayed"),
    "unseen_evaluation": (_evaluation, "candidate_summary_matched"),
    "real_followup": (_prospective, "followup_summary_matched"),
    "documentation": (_review, "references_linked"),
}


def _packet(folder):
    if folder is None:
        return {}
    root = Path(folder)
    _require(
        root.is_dir() and not root.is_symlink(), "expected a review packet directory"
    )
    files = {name for group in CHECKS.values() for name in group}
    items = {}
    for path in root.iterdir():
        _require(
            path.name in files and path.is_file() and not path.is_symlink(),
            "review packet contains an unrecognized entry",
        )
        with path.open("rb") as fp:
            raw = fp.read(LIMIT + 1)
        _require(len(raw) <= LIMIT, "review receipt exceeds the size limit")
        try:
            items[path.name] = parse(raw)
        except (ValueError, RecursionError, OverflowError):
            raise ValueError("invalid review receipt JSON") from None
    return items


def _assess(records, *, source):
    verified = check(source=source)
    pending, stages = [], {}
    if not verified["source_checked"]:
        pending.append("source_archive")
    for name, required in CHECKS.items():
        validate, expected = VERIFIERS[name]
        if any(k not in records for k in required):
            stages[name] = "missing"
        elif name == "documentation" and pending:
            stages[name] = "waiting_for_evidence"
        else:
            try:
                stages[name] = validate(records, verified)
            except (
                KeyError,
                AttributeError,
                TypeError,
                IndexError,
                ValueError,
                RecursionError,
                OverflowError,
            ):
                raise ValueError(f"invalid or incompatible {name} receipt") from None
        if stages[name] != expected:
            pending.append(name)
    if records and verified != check(source=source):
        raise ValueError("inventory changed while checking evidence")
    return {
        "inventory": verified,
        "checks": stages,
        "pending": pending,
        "packet_complete": not pending,
        "state": "evidence_missing" if pending else "human_review_required",
        "manual_checks": list(REFERENCES),
    }


def assess(*, source=None, packet=None):
    """An internally consistent packet can be submitted for human review, never auto-published."""
    records = _packet(packet)
    result = _assess(records, source=source)
    # Replaying an independent receipt starts fresh workers and can take minutes.
    # Return only a result that still matches the supplied documents.
    _require(
        hash_value(records) == hash_value(_packet(packet)),
        "review receipts changed during verification",
    )
    return result


def _references(references):
    path = Path(references)
    _require(path.is_file() and not path.is_symlink(), "expected a reference file")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    _require(len(raw) <= LIMIT, "oversize reference file")
    try:
        return parse(raw)
    except (ValueError, OverflowError, RecursionError):
        raise ValueError("invalid review references") from None


def index(*, source, packet, references):
    """Link six checked receipts to the digests supplied by the reviewers."""
    records = _packet(packet)
    expected = {
        f for stage, group in CHECKS.items() if stage != "documentation" for f in group
    }
    _require(
        set(records) == expected, "expected exactly six receipts without a review index"
    )
    refs = _references(references)
    inventory = check(source=source)
    doc = {
        "schema": SCHEMA,
        "protocol_id": inventory["protocol_id"],
        "release_id": inventory["release_id"],
        "receipts": {name: hash_value(value) for name, value in records.items()},
        "references": refs,
    }
    items = {**records, "review.json": doc}
    _review(items, inventory)
    result = _assess(items, source=source)
    _require(result["packet_complete"], "evidence missing or demonstration only")
    _require(
        hash_value(refs) == hash_value(_references(references)),
        "review references changed during verification",
    )
    _require(
        hash_value(records) == hash_value(_packet(packet)),
        "review receipts changed during verification",
    )
    with (Path(packet) / "review.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
    return result
