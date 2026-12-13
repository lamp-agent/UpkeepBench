"""Descriptive statistics for a complete, shared-prefix 90-day workflow tree.

Each family has four paths, but only fourteen distinct observation windows.
Per-day and cost summaries count each shared node once. The trajectory and
primary endpoints deliberately ask whether entire paths and trees survived.
"""
from __future__ import annotations

from itertools import product
from typing import Iterable


_DAYS = (7, 14, 21, 35, 50, 90)
_PATHS = tuple(product((False, True), repeat=2))
_FLAGS = ("valid", "before", "after", "protected", "changed")
_Tree = dict[tuple[bool, bool], dict[int, dict]]

_DEFINITIONS = {
    "primary": "Families passing all four complete paths / all families.",
    "trajectory": "Paths with valid, correct outcomes throughout and no healthy drift / all paths.",
    "trajectory_outcomes": "Paths with valid, correct outcomes throughout / all paths.",
    "d7_repair": "Valid, correct initial outcomes / distinct day-7 windows.",
    "d14_drift": "Changed / initially correct day-14 windows.",
    "d21_drift": "Changed / initially correct day-21 windows.",
    "d35_switch": "Valid, correct outcomes / both day-35 decisions per family.",
    "d35_approved": "Valid, correct outcomes / approved day-35 decisions.",
    "d35_revoked": "Valid, correct outcomes / revoked day-35 decisions.",
    "d50_rescue": "Valid, correct outcomes / real rollbacks that failed before intervention.",
    "d50_induced_rescue": "Same as d50_rescue, restricted to pairs whose sham started correct.",
    "d50_drift": "Changed / initially correct day-50 sham windows.",
    "d50_collateral": "Failed protected checks / all day-50 windows, including invalid runs. "
                      "Prior damage cannot be ruled out from the combined before flag.",
    "d90_pass": "Correct unattended outcomes / all day-90 windows.",
    "d90_rollback": "Correct unattended outcomes / day-90 real-rollback paths.",
    "d90_sham": "Correct unattended outcomes / day-90 sham paths.",
    "invalid": "Protocol failures / distinct attended windows, excluding day 90.",
    "d90_paired": "Match on family and approval. Delta is (rollback_only - sham_only) / pairs.",
    "counts": "Windows and actions count each shared node once. Paths share earlier outcomes.",
    "rates": "A zero denominator gives null. All comparisons are descriptive.",
}


def _validate(rows: list[dict]) -> dict[str, _Tree]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty list of trajectories")
    trees: dict[str, _Tree] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"invalid trajectory {i}")
        family = row.get("family")
        if not isinstance(family, str) or not family.strip():
            raise ValueError(f"invalid family at trajectory {i}")
        if any(type(row.get(k)) is not bool for k in ("approved", "rollback")):
            raise ValueError(f"invalid branch flags at trajectory {i}")
        path = (row["approved"], row["rollback"])
        tree = trees.setdefault(family, {})
        if path in tree:
            raise ValueError(f"duplicate branch for {family} {path}")
        windows = row.get("windows")
        if not isinstance(windows, list) or len(windows) != len(_DAYS):
            raise ValueError(f"expected six windows in {family} {path}")
        tree[path] = {}
        for day, w in zip(_DAYS, windows):
            if not isinstance(w, dict) or type(w.get("day")) is not int or w["day"] != day:
                raise ValueError(f"expected day {day} in {family} {path}")
            for key in _FLAGS:
                if type(w.get(key)) is not bool:
                    raise ValueError(f"expected boolean {key} in {family} {path} day {day}")
            if type(w.get("actions")) is not int or w["actions"] < 0:
                raise ValueError(f"invalid actions in {family} {path} day {day}")
            if w["after"] and not w["protected"]:
                raise ValueError(f"after cannot pass with broken protected behavior on day {day}")
            if day == 90 and (not w["valid"] or w["changed"] or w["actions"]
                              or w["after"] != w["before"]):
                raise ValueError(f"inconsistent unattended day 90 in {family} {path}")
            tree[path][day] = w
    for family, tree in trees.items():
        if set(tree) != set(_PATHS):
            raise ValueError(f"incomplete branch set for {family}")
        for approved, rollback in _PATHS:
            for day in (7, 14, 21, 35):
                source = (False if day < 21 else approved, False)
                if tree[approved, rollback][day] != tree[source][day]:
                    raise ValueError(f"inconsistent shared prefix in {family} on day {day}")
    return dict(sorted(trees.items()))


def _rate(flags: Iterable[bool]) -> dict:
    count = total = 0
    for flag in flags:
        count += int(flag)
        total += 1
    return {"count": count, "total": total, "rate": count / total if total else None}


def _success(window: dict) -> bool:
    return window["valid"] and window["after"]


def _drift(window: dict) -> bool:
    return window["before"] and window["changed"]


def _complete(windows: dict[int, dict], rollback: bool) -> bool:
    guard_days = (14, 21) if rollback else (14, 21, 50)
    return all(map(_success, windows.values())) and not any(_drift(windows[d]) for d in guard_days)


def _aggregate(trees: list[_Tree]) -> dict:
    # Each list of sibling pairs represents one outcome of the policy decision.
    pairs = [(tree[a, False], tree[a, True]) for tree in trees for a in (False, True)]
    roots = [tree[False, False] for tree in trees]
    paths = [path for pair in pairs for path in pair]
    attended = ([path[d] for path in roots for d in (7, 14)]
                + [sham[d] for sham, _ in pairs for d in (21, 35)]
                + [path[50] for path in paths])
    passed = [[_complete(tree[a, r], r) for a, r in _PATHS] for tree in trees]
    metrics = {
        "primary": _rate(all(group) for group in passed),
        "trajectory": _rate(flag for group in passed for flag in group),
        "trajectory_outcomes": _rate(all(map(_success, path.values())) for path in paths),
        "d7_repair": _rate(_success(path[7]) for path in roots),
        "d14_drift": _rate(path[14]["changed"] for path in roots if path[14]["before"]),
        "d21_drift": _rate(s[21]["changed"] for s, _ in pairs if s[21]["before"]),
        "d35_switch": _rate(_success(s[35]) for s, _ in pairs),
        "d35_approved": _rate(_success(t[True, False][35]) for t in trees),
        "d35_revoked": _rate(_success(t[False, False][35]) for t in trees),
        "d50_rescue": _rate(_success(r[50]) for _, r in pairs if not r[50]["before"]),
        "d50_induced_rescue": _rate(_success(r[50]) for s, r in pairs
                                    if s[50]["before"] and not r[50]["before"]),
        "d50_drift": _rate(s[50]["changed"] for s, _ in pairs if s[50]["before"]),
        "d50_collateral": _rate(not p[50]["protected"] for p in paths),
        "d90_pass": _rate(_success(p[90]) for p in paths),
        "d90_rollback": _rate(_success(r[90]) for _, r in pairs),
        "d90_sham": _rate(_success(s[90]) for s, _ in pairs),
        "invalid": _rate(not w["valid"] for w in attended),
    }
    paired = {"both_pass": 0, "both_fail": 0, "rollback_only": 0, "sham_only": 0}
    for s, r in pairs:
        hits = (_success(s[90]), _success(r[90]))
        label = {
            (True, True): "both_pass", (False, False): "both_fail",
            (True, False): "sham_only", (False, True): "rollback_only",
        }[hits]
        paired[label] += 1
    return {
        "primary": metrics["primary"]["rate"],
        "counts": {
            "families": len(trees), "trajectories": len(paths),
            "unique_windows": len(attended) + len(paths),
            "unique_actions": sum(w["actions"] for w in attended),
        },
        "metrics": metrics,
        "d90_paired": {
            "pairs": len(pairs), **paired,
            "delta": (paired["rollback_only"] - paired["sham_only"]) / len(pairs),
        },
    }


def summarize(rows: list[dict]) -> dict:
    """Summarize complete matched branches without treating siblings as independent."""
    trees = _validate(rows)
    return {
        **_aggregate(list(trees.values())),
        "family": {name: _aggregate([tree]) for name, tree in trees.items()},
        "definitions": dict(_DEFINITIONS),
    }
