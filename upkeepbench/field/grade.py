"""Outcome-only service checks on real snapshots, including before intervention."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..lab.catalog import hash_value
from ..lab.execute import execute, IMAGE
from ..lab.guest import canonical
from .engine import replay, trajectory
from .panel import manifest
from .stats import summarize


def probes(s, event):
    """Last primary request and second protected request are reserved until day 90."""
    day = event["day"]
    active = s.switched if event["switched"] else s.upgraded
    if day == 90:
        selected = [active[-1], *s.protected[1:]]
        if not event["switched"]:
            selected.append(s.old[-1])
    else:
        selected = [*active[:-1], s.protected[0]]
        if not event["switched"]:
            selected.extend(s.old[:-1])
    return selected


def grade_one(s, tree, backend="docker"):
    # Use a separate batch per distinct installed program and settings. Do not
    # include reference code, information about outcomes or other states.
    tests, groups = {}, {}
    for node, event in tree["events"].items():
        tests[node] = probes(s, event)
        for edge in ("pre", "post"):
            batch = groups.setdefault(event[edge], {})
            for p in tests[node]:
                batch[p.name] = p
    outcomes = {}
    for key, batch in groups.items():
        results = execute([(tree["states"][key], p.request) for p in batch.values()], backend)
        if len(results) != len(batch):
            raise RuntimeError("incomplete worker output")
        outcomes[key] = {
            p.name: {"pass": "value" in r and canonical(r["value"]) == canonical(p.expected),
                     "observed": r, "expected": p.expected}
            for p, r in zip(batch.values(), results)
        }

    protected = {p.name for p in s.protected}
    windows = {}
    for node, event in tree["events"].items():
        before, after = outcomes[event["pre"]], outcomes[event["post"]]
        names = [p.name for p in tests[node]]
        windows[node] = {
            **event, "node": node, "before": all(before[n]["pass"] for n in names),
            "after": all(after[n]["pass"] for n in names),
            "protected": all(after[n]["pass"] for n in names if n in protected),
            "probes": names, "failed": [n for n in names if not after[n]["pass"]],
            "prior_failed": [n for n in names if not before[n]["pass"]],
        }
    rows = [{**r, "windows": [windows[n] for n in r["nodes"]]} for r in tree["branches"]]
    return rows, outcomes


def evidence_id(rows):
    return hash_value(sorted(rows, key=lambda r: (r["family"], r["approved"], r["rollback"])))


def grade(panel, *, log=None, policy=None, workers=2):
    if (log is None) == (policy is None):
        raise ValueError("choose a recorded trial or an internal control")
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("use 1 to 8 workers")
    info = manifest(panel)
    if log is not None:
        if log["manifest"] != info or set(log["actions"]) != {s.name for s in panel}:
            raise ValueError("candidate coverage or panel mismatch")
    backend = "docker"

    def trial(s):
        tree = (trajectory(s, policy=policy) if log is None else
                replay(s, log["actions"][s.name], log["mode"]))
        return grade_one(s, tree, backend)

    rows, evidence = [], {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for s, (branches, results) in zip(panel, pool.map(trial, panel)):
            rows.extend(branches)
            evidence[s.name] = results
    return {"manifest": info, "label": policy if log is None else log["label"],
            "mode": "standard" if log is None else log["mode"], "control": policy is not None,
            "action_sha256": hash_value(log["actions"]) if log else None,
            "backend": backend, "image": IMAGE, "outcomes_sha256": evidence_id(rows),
            "summary": summarize(rows), "rows": rows, "evidence": evidence}
