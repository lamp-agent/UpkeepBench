"""Pair raw observations by upstream change and condition. No model or judge is involved."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import runtime, sources
from .catalog import ROOT, SIDES, suite, validate_observation

SCHEMA = "upkeepbench.incidents/1"
# Binds the distributed source lock, exact observations and derived table together.
RECEIPT = "f02471b91ef5dfd42884f7f8a823888473bf063c9a3b2af4c3fb37cc71ec4517"


def save(path: Path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as target:
        json.dump(obj, target, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
        target.write("\n")


def design(items, locks):
    if set(items) != set(locks):
        raise ValueError("incomplete source locks")
    entries = {}
    for name, incident in items.items():
        files = locks[name]
        if not isinstance(files, dict) or set(files) != set(SIDES):
            raise ValueError(f"missing revision for {name}")
        for group in files.values():
            if not isinstance(group, dict) or set(group) != set(incident.spec["files"]):
                raise ValueError(f"unexpected source inventory for {name}")
            for item in group.values():
                sources.validate_fingerprint(item)
        if files["before"] == files["after"]:
            raise ValueError(f"identical sources for {name}")
        entries[name] = {**incident.identity, "files": files}
    languages = sorted({c.language for c in items.values()})
    return {
        "schema": SCHEMA,
        "workers": {k: runtime.worker_spec(k) for k in languages},
        "incidents": entries,
    }


def verify_design(items, document):
    entries = document.get("incidents") if isinstance(document, dict) else None
    if not isinstance(entries, dict) or any(not isinstance(row, dict) for row in entries.values()):
        raise ValueError("invalid incident design")
    locks = {name: row.get("files") for name, row in entries.items()}
    if canonical(design(items, locks)) != canonical(document):
        raise ValueError("definition, source inventory, probe or worker has changed")
    return locks


def differences(case, observed):
    validate_observation(observed)
    expected = case["expected"]
    if set(expected) != set(observed):
        raise ValueError(f"incomplete or unexpected observation fields for {case['id']}")
    return sorted(k for k in expected if canonical(observed[k]) != canonical(expected[k]))


def keys(items, sides=SIDES):
    return [
        (name, case["id"], side)
        for name, inc in sorted(items.items())
        for case in inc.cases
        for side in sides
    ]


def capture(items, files, *, workers=2, sides=SIDES, reverse=False):
    """Run fresh containers in either order. Never pass answers or side names to the guest."""
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("workers must be in 1..8")
    tasks = keys(items, sides)
    inputs = {(name, case["id"]): case["input"] for name, item in items.items() for case in item.cases}

    def observe(key):
        name, condition, side = key
        result = runtime.run(items[name], files[name][side], inputs[name, condition])
        return {"incident": name, "condition": condition, "side": side, "observed": result}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(observe, reversed(tasks) if reverse else tasks))
    return rows[::-1] if reverse else rows


def ledger(document, rows):
    return {"schema": SCHEMA, "design": hash_value(document), "observations": rows}


def score(items, document, record):
    """Malformed or incomplete observations invalidate a run, including failed imports."""
    locks = verify_design(items, document)
    rows = record.get("observations") if isinstance(record, dict) else None
    if not isinstance(rows, list) or canonical(ledger(document, rows)) != canonical(record):
        raise ValueError("ledger is not bound to this design")
    expected = keys(items)
    if len(rows) != len(expected):
        raise ValueError("missing or extra observations")
    observed = {}
    for key, row in zip(expected, rows):
        if (
            not isinstance(row, dict)
            or set(row) != {"incident", "condition", "side", "observed"}
            or key != (row["incident"], row["condition"], row["side"])
        ):
            raise ValueError("mismatched, duplicated or out-of-order observation")
        observed[key] = row["observed"]

    outcomes = {}
    totals = {
        "projects": len({c.spec["repo"] for c in items.values()}),
        "changes": len(items),
        "reproduced": 0,
        "incidents": 0,
        "corrected": 0,
        "controls": 0,
        "preserved": 0,
        "observations": len(rows),
    }
    for name, inc in sorted(items.items()):
        conditions = []
        for case in inc.cases:
            delta = {side: differences(case, observed[name, case["id"], side]) for side in SIDES}
            trigger = case["kind"] == "incident"
            baseline = {**case["expected"], **case.get("symptom", {})}
            matched = (
                canonical(observed[name, case["id"], "before"]) == canonical(baseline)
                and not delta["after"]
            )
            totals["incidents" if trigger else "controls"] += 1
            totals["corrected" if trigger else "preserved"] += int(matched)
            conditions.append(
                {"id": case["id"], "kind": case["kind"], "mismatches": delta, "matched": matched}
            )
        reproduced = all(c["matched"] for c in conditions)
        totals["reproduced"] += int(reproduced)
        outcomes[name] = {
            "repo": inc.spec["repo"],
            "reproduced": reproduced,
            "conditions": conditions,
            "changed_files": sorted(
                p for p in inc.spec["files"] if locks[name]["before"][p] != locks[name]["after"][p]
            ),
        }
    return {
        "schema": SCHEMA,
        "design": hash_value(document),
        "ledger": hash_value(record),
        "totals": totals,
        "changes": outcomes,
    }


def load(root=ROOT):
    items = suite()
    document, record, results = (
        parse((root / (name + ".json")).read_bytes()) for name in ("design", "ledger", "results")
    )
    actual = score(items, document, record)
    if canonical(actual) != canonical(results):
        raise ValueError("stored results disagree with the observations")
    if hash_value(actual) != RECEIPT:
        raise ValueError("published evidence has changed")
    return items, document, record, actual


def check(root=ROOT):
    """Validate every file and recompute every result without a network or Docker."""
    return load(root)[-1]


def select(items, names=None):
    if names is None:
        return items
    if not names or len(set(names)) != len(names) or not set(names) <= set(items):
        raise ValueError("select one or more distinct IDs from incidents list")
    return {k: items[k] for k in sorted(names)}


def replay(items, document, record, cache, workers=2, reverse=False):
    files = {
        name: sources.materialize(inc, cache, document["incidents"][name]["files"])
        for name, inc in items.items()
    }
    actual = capture(items, files, workers=workers, reverse=reverse)
    expected = [r for r in record["observations"] if r["incident"] in items]
    if canonical(expected) != canonical(actual):
        changes = [
            "/".join(r[k] for k in ("incident", "condition", "side"))
            for r, o in zip(actual, expected)
            if canonical(r) != canonical(o)
        ]
        raise ValueError("fresh observations disagree with archive: " + ", ".join(changes))
    return len(actual)
