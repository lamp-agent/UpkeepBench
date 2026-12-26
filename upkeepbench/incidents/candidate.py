"""Apply frozen probes to another revision. A broken probe is never a product failure."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import runtime, sources
from .study import differences

SCHEMA = "upkeepbench.incidents.candidate/1"


def _trial(item, files, case):
    if set(files) != set(item.spec["files"]):
        return {"missing": sorted(set(item.spec["files"]) - set(files))}
    try:
        return {"observed": runtime.run(item, files, case["input"])}
    except runtime.ProbeError as error:
        # Retain only an exception category. Local paths and tool output stay off the record.
        categories = re.findall(r"^(?:[a-zA-Z_][\w.]*\.)?([A-Za-z]+Error)(?::|$)", str(error), re.M)
        return {"incomplete": categories[-1] if categories else "ProbeError"}


def measure(items, document, files, revision, workers=2):
    """Each supplied file must be from the same commit of the same project."""
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("workers must be in 1..8")
    if not items or set(files) != set(items) or len({i.spec["repo"] for i in items.values()}) != 1:
        raise ValueError("compare requires items from a single repository")
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("revision must be a full commit ID")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {
            (name, k["id"]): pool.submit(_trial, items[name], files[name], k)
            for name in sorted(items)
            for k in items[name].cases
        }
        evidence = {
            name: {
                "files": {p: sources.fingerprint(v) for p, v in files[name].items()},
                "conditions": {k["id"]: jobs[name, k["id"]].result() for k in items[name].cases},
            }
            for name in sorted(items)
        }
    return assess(items, document, evidence, revision)


def assess(items, document, evidence, revision):
    """Recompute all classifications from the recorded input inventory and outputs."""
    if not items or not isinstance(evidence, dict) or set(evidence) != set(items):
        raise ValueError("incomplete candidate evidence")
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("invalid candidate revision")
    repos = {item.spec["repo"] for item in items.values()}
    if len(repos) != 1:
        raise ValueError("candidate spans different repositories")
    summary = {
        k: 0 for k in ("healthy", "historical", "other_mismatch", "control_mismatch", "incomplete")
    }
    details = {}
    shared = {}
    for name, item in sorted(items.items()):
        row = evidence[name]
        if (
            not isinstance(row, dict)
            or set(row) != {"files", "conditions"}
            or not isinstance(row["files"], dict)
            or not isinstance(row["conditions"], dict)
            or not set(row["files"]) <= set(item.spec["files"])
            or set(row["conditions"]) != {k["id"] for k in item.cases}
        ):
            raise ValueError(f"invalid comparison for {name}")
        fixed = document["incidents"][name]["files"]["after"]
        missing = sorted(set(item.spec["files"]) - set(row["files"]))
        changed = sorted(
            p for p in set(fixed) | set(row["files"]) if row["files"].get(p) != fixed.get(p)
        )
        for path in item.spec["files"]:
            meta = row["files"].get(path)
            if path not in missing:
                sources.validate_fingerprint(meta)
            if shared.setdefault(path, meta) != meta:
                raise ValueError("inconsistent candidate source for " + path)
        for side in ("before", "after"):
            if (
                revision == item.spec[side]
                and row["files"] != document["incidents"][name]["files"][side]
            ):
                raise ValueError("sources disagree with pinned revision")
        tests = {}
        for case in item.cases:
            record = row["conditions"][case["id"]]
            if not isinstance(record, dict) or len(record) != 1:
                raise ValueError("invalid condition evidence")
            delta = None
            if missing:
                if record != {"missing": missing}:
                    raise ValueError("missing input files cannot be scored")
                status = "incomplete"
            elif "incomplete" in record:
                if not isinstance(record["incomplete"], str) or not re.fullmatch(
                    "[A-Za-z]+Error", record["incomplete"]
                ):
                    raise ValueError("invalid execution status")
                status = "incomplete"
            elif "observed" in record:
                actual = record["observed"]
                delta = differences(case, actual)
                if not delta:
                    status = "healthy"
                elif case["kind"] == "control":
                    status = "control_mismatch"
                elif canonical(actual) == canonical({**case["expected"], **case["symptom"]}):
                    status = "historical"
                else:
                    status = "other_mismatch"
            else:
                raise ValueError("missing candidate observation")
            summary[status] += 1
            tests[case["id"]] = {"status": status, "mismatches": delta}
        details[name] = {"missing_files": missing, "changed_from_fixed": changed, "conditions": tests}
    return {
        "schema": SCHEMA,
        "design": hash_value(document),
        "probes": {name: item.identity for name, item in items.items()},
        "revision": revision,
        "repo": next(iter(repos)),
        "evidence": evidence,
        "results": details,
        "counts": summary,
    }


def compare(items, document, checkout, revision, workers=2):
    if len({item.spec["repo"] for item in items.values()}) != 1:
        raise ValueError("select changes from one project")
    files = {name: sources.revision_files(item, checkout, revision) for name, item in items.items()}
    return measure(items, document, files, revision, workers)


def validate(items, document, report):
    if not isinstance(report, dict):
        raise ValueError("invalid report")
    result = assess(items, document, report.get("evidence"), report.get("revision"))
    if canonical(report) != canonical(result):
        raise ValueError("candidate results disagree with the recorded observations")
    return result


def exit_code(report):
    totals = report["counts"]
    if totals["incomplete"]:
        return 2
    return int(any(v for k, v in totals.items() if k != "healthy"))
