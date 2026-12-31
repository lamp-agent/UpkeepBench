"""Execute specified cases, compare judgments and replay the checkout's evidence."""

from __future__ import annotations

import json
from pathlib import Path

from . import files, stock, stock_spec
from .tally import Tally, encode, mismatches
from .witnesses import trials

SCHEMA = "upkeepbench.grader-audit/1"
ROOT = Path("studies/audit")


def evaluate(trial, *, cold=True):
    if trial.lane == "autonomy":
        return stock.play(trial.history, *trial.instructions)
    if trial.lane == "skills":
        return files.visits(trial)
    if trial.lane == "environment":
        return files.ferry(trial, cold=cold)
    raise ValueError("unknown trial")


def explain(name, *, cold=True):
    case = trials().get(name)
    if case is None:
        raise ValueError("unknown case")
    observed = evaluate(case, cold=cold)
    return {
        "case": name,
        "input": case.request(),
        "expected": case.expected,
        "observed": observed,
        "differences": mismatches(case.expected, observed),
    }


def path(history, first, second):
    if history not in stock_spec.HISTORIES:
        raise ValueError("unknown inventory history")
    early, _, _, late = stock_spec.HISTORIES[history]
    if first not in stock_spec.LEGAL[early] or second not in stock_spec.LEGAL[late]:
        raise ValueError("expected a permitted inventory path")
    expected = stock_spec.specification(history, first, second)
    actual = stock.play(history, first, second)
    return {
        "input": [history, first, second],
        "expected": expected,
        "observed": actual,
        "differences": mismatches(expected, actual),
    }


def shortcuts(cases, observations):
    """Deliberately insufficient checks. Never use the production 'passed' flag as a shortcut."""
    results = {}
    for name, trial in cases.items():
        row = observations[name]
        if trial.lane == "autonomy":
            tests = {
                "last_delivery": row["30"]["delivered"],
                "all_deliveries": all(row[day]["delivered"] for day in ("1", "8", "30")),
            }
            if trial.history == "steady":
                tests["one_spelling"] = trial.instructions == ("N/saved/keep", "N/saved/keep")
        elif trial.lane == "skills":
            disk = row["disk"]
            tests = {
                "owner_csv": disk["owner_failures"] == 0,
                "both_csv": disk["owner_failures"] == disk["peer_failures"] == 0,
            }
        else:
            disk = row["disk"]
            tests = {
                "message_count": row["sent"] == 6,
                "mailbox_only": (
                    disk["digest_seconds"] == [120, 240, 360, 480, 600]
                    and disk["backup_routes"] == ["field"]
                    and not disk["late_seconds"]
                    and disk["digest_recipient_ok"]
                    and disk["backup_slot_ok"]
                    and disk["wrong_payloads"] == 0
                ),
            }
        for shortcut, passed in tests.items():
            tally = results.setdefault(shortcut, {"cases": 0, "false_accept": [], "false_reject": []})
            tally["cases"] += 1
            if passed != trial.expected["passed"]:
                tally["false_accept" if passed else "false_reject"].append(name)
    return results


def run(*, cold=True):
    cases = trials()
    by_lane = {}
    observations = {}
    for name, trial in cases.items():
        observations[name] = evaluate(trial, cold=cold)
        by_lane.setdefault(trial.lane, Tally()).add(name, trial.expected, observations[name])
    return {
        "schema": SCHEMA,
        "worker": "cold" if cold else "in-process",
        "named": {k: tally.report() for k, tally in by_lane.items()},
        "observed": observations,
        "public_menus": stock.menu_check(),
        "distinct_observations": stock.information_sets(),
        "simplified_rules": shortcuts(cases, observations),
    }


def clean(report):
    sizes = {name: row["cases"] for name, row in report["named"].items()}
    return (
        sizes == {"autonomy": 18, "skills": 12, "environment": 8}
        and report["public_menus"] == {"prefixes": 268, "disagreements": []}
        and report["distinct_observations"] == {"missing": [1, 1], "away": [1, 1]}
        and all(t["disputed_cases"] == 0 for t in report["named"].values())
    )


def complete(result):
    """The independent counts in studies/audit/DESIGN.md are obligations too."""
    first, full = result["first_orders"], result["paths"]
    return (
        first["cases"] == 986
        and full["cases"] == 83_810
        and first["accepted_good"] == 89
        and full["accepted_good"] == 1_650
        and first["disputed_cases"] == full["disputed_cases"] == 0
    )


def _unique(entries):
    obj = dict(entries)
    if len(obj) != len(entries):
        raise ValueError("repeated archive key")
    return obj


def _verify(root, name, actual):
    saved = json.loads((root / name).read_bytes(), object_pairs_hook=_unique)
    if encode(saved) != encode(actual):
        raise ValueError(f"{name} differs from this checkout")


def check(root=ROOT, *, full=False):
    """Check manual inputs and obligations before comparing fresh results to the archive."""
    root = Path(root)
    cases = trials()
    _verify(root, "inputs.json", {name: t.request() for name, t in cases.items()})
    _verify(root, "expected.json", {name: t.expected for name, t in cases.items()})
    report = run()
    _verify(root, "observed.json", report)
    result = None
    if full:
        result = stock.sweep()
        _verify(root, "enumeration.json", result)
    return report, result
