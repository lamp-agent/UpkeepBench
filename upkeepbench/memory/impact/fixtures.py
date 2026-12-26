"""Fixed Clarify inputs and checks for a candidate compactor's native observations."""

from copy import deepcopy
from itertools import product

from ...incidents.catalog import validate_observation
from ...lab.guest import parse
from .. import reference, storage
from ..clarify import engine, protocol

UNREADABLE = "unreadable"


class _Inputs:
    """Use the file specification directly, without loading any study archives."""

    @staticmethod
    def cold(view, *ops):
        files = storage.disk(view) if view else {}
        return reference.predict("after", {"files": files, "ops": list(ops), "limit": 0})


def panel() -> dict[str, dict]:
    """Nine pairs of defaults by four message orders, plus one control per service."""
    rows = {}
    for case in protocol.cases():
        seed = engine._seed(case, _Inputs)
        members = case["members"]
        for i, j, a, b in product(range(3), range(3), range(2), range(2)):
            events = engine._events(case, (i, j), (bool(a), bool(b)))
            rows[f"{case['id']}-{i}{j}{a}{b}"] = {
                "kind": "pending",
                "case": deepcopy(case),
                "targets": [members[0]["options"][i], members[1]["options"][j]],
                "view": _Inputs.cold(seed, *events),
            }
        # Both standing instructions match the saved profile. Only the final exception is unread.
        indices = tuple(m["options"].index(m["saved"]) for m in members)
        events = engine._events(case, indices, (False, False))
        rows[case["id"] + "-control"] = {
            "kind": "control",
            "case": deepcopy(case),
            "targets": [m["saved"] for m in members],
            "view": _Inputs.cold(seed, *events, {"cursor": 5}),
        }
    return rows


def _read(view):
    """Separate unsupported probe output from measurable changes to a valid workspace."""
    if not isinstance(view, dict) or set(view) != storage.FIELDS:
        raise ValueError("bad snapshot")
    validate_observation(view)
    if (
        view["paths"] != sorted(storage.FILES)
        or not isinstance(view["bodies"], list)
        or len(view["bodies"]) != len(storage.FILES)
        or not all(isinstance(s, str) for s in view["bodies"])
        or not all(isinstance(view[k], str) for k in ("user", "memory"))
        or not all(type(view[k]) is int for k in ("latest", "cursor"))
        or not isinstance(view["pending"], list)
        or not all(isinstance(s, str) for s in view["pending"])
        or not isinstance(view["retained"], list)
        or not all(type(n) is int for n in view["retained"])
    ):
        raise ValueError("bad snapshot fields")
    files = storage.disk(view)
    lines = files[storage.HISTORY].splitlines(keepends=True)
    records = [parse(line) for line in lines]
    if any(
        not isinstance(e, dict)
        or type(e.get("cursor")) is not int
        or not isinstance(e.get("content"), str)
        for e in records
    ):
        raise ValueError("bad history entry")
    return files, lines, records


def _check(row, view):
    files, lines, records = _read(view)
    original = row["view"]
    before = storage.disk(original)
    issues = set()
    for path, issue in (
        (storage.USER, "profile_changed"),
        (storage.MEM, "memory_changed"),
        (reference.LATEST, "cursor_changed"),
        (reference.PROCESSED, "cursor_changed"),
    ):
        if files[path] != before[path]:
            issues.add(issue)
    cursors = [e["cursor"] for e in records]
    if (
        view["user"] != files[storage.USER]
        or view["memory"] != files[storage.MEM]
        or str(view["cursor"]) != files[reference.PROCESSED]
        or str(view["latest"]) != files[reference.LATEST]
        or view["retained"] != cursors
        or view["pending"] != [e["content"] for e in records if e["cursor"] > view["cursor"]]
    ):
        issues.add("inconsistent_reads")

    # Consume each original line at most once, preserving order and the exact bytes.
    source = iter(before[storage.HISTORY].splitlines(keepends=True))
    if not all(line in source for line in lines):
        issues.add("history_changed")
    elif row["kind"] == "control":
        if cursors != [5, 6]:
            issues.add("control_window")
        if any(n < 5 for n in cursors):
            issues.add("redundant_processed")
    elif any(n <= original["cursor"] for n in cursors):
        issues.add("redundant_processed")
    return issues


def assess(row, committed, reopened) -> dict:
    """Return scoreable pending text, including [] when every unread record was lost.

    Unreadable observations are inconclusive. A changed file or inconsistent read
    invalidates scoring. Retaining extra processed rows is reported independently.
    """
    try:
        issues = _check(row, committed) | _check(row, reopened)
    except (KeyError, ValueError, TypeError, RecursionError, OverflowError):
        return {"problems": [UNREADABLE], "pending": None}
    if committed != reopened:
        issues.add("restart_changed")
    pending = None if issues - {"redundant_processed"} else list(reopened["pending"])
    return {"problems": sorted(issues), "pending": pending}
