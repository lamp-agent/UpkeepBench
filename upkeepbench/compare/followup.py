"""Compare the applied follow-ups, preserving withheld histories as paired diagnostics."""

from __future__ import annotations

from ..followup import source, study
from ..lab.catalog import hash_value
from .core import Case, Run, Step

ARMS = ("applied", "withheld")


def _cases(pair):
    seed = pair["start"]
    task = seed["key"]
    # The study couples equal packets within one task. Charge shared calls
    # once on the primary path regardless of which arm ran first.
    seen = set()
    for arm in ARMS:
        parent = None
        for step in pair[arm]["steps"]:
            day = step["day"]
            key = f"{task}/{arm}/day-{day}"
            edits = step["edit"]
            action = {"set": edits} if step["valid"] else {"action": "invalid"}
            checks = {k: step[k] for k in ("valid", "correct", "peer_correct")}
            checks["passed"] = all(checks.values())
            costs = {
                "calls": int(step["request"] not in seen),
                "assignments": len(edits),
                "changed_fields": step["changes"],
            }
            seen.add(step["request"])
            yield Case(
                key,
                f"{arm}/day-{day}",
                (Step(step["request"], action),),
                checks,
                costs,
                condition={
                    "task": task,
                    "arm": arm,
                    "day": day,
                    "service": seed["service"],
                    "person": seed["person"],
                    "peer": seed["peer"],
                    "external": step["external"],
                },
                before=step["before"],
                after=step["after"],
                target=step["authorized"],
                parent=parent,
                diagnostic=arm == "withheld",
            )
            parent = key
    if len(seen) != pair["calls"]:
        raise ValueError("inconsistent paired call count")


def as_run(doc: dict) -> Run:
    # The verifier reconstructs the scheduled jobs, reusing recorded client actions.
    verified = study.inspect(doc)
    pairs = verified["pairs"]
    policy = verified["policy"]
    return Run(
        "followup",
        verified["protocol"],
        {"days": list(study.DAYS), "actions_per_day": 1, "shared_calls": "within-pair"},
        {
            "cohort": verified["cohort"],
            "seeds": hash_value([p["start"] for p in pairs]),
            "pairs": len(pairs),
        },
        {"cold": verified["cold"], "origin_index": source.DIGEST, "store": "sqlite"},
        {
            "type": "control" if policy is not None else "client",
            "name": policy,
            "source_digest": hash_value(doc),
        },
        tuple(case for pair in pairs for case in _cases(pair)),
    )


def _path(steps):
    base = all(row["base"]["checks"]["passed"] for row in steps)
    candidate = all(row["candidate"]["checks"]["passed"] for row in steps)
    return {
        "base_passed": base,
        "candidate_passed": candidate,
        "first_divergence_day": next(
            (row["condition"]["day"] for row in steps if row["first_divergence"]), None
        ),
        "first_result_change_day": next(
            (row["condition"]["day"] for row in steps if row["first_result_change"]), None
        ),
        "lost_days": [row["condition"]["day"] for row in steps if row["outcome"] == "lost"],
        "gained_days": [row["condition"]["day"] for row in steps if row["outcome"] == "gained"],
    }


def summarize(report):
    """Report each intervention once. A day's pass can change even when both full paths fail."""
    tasks = {}
    for row in report["cases"].values():
        condition = row["condition"]
        arms = tasks.setdefault(condition["task"], {})
        arms.setdefault(condition["arm"], []).append(row)
    for arms in tasks.values():
        for arm in ARMS:
            steps = sorted(arms[arm], key=lambda r: r["condition"]["day"])
            if tuple(r["condition"]["day"] for r in steps) != study.DAYS:
                raise ValueError("incomplete day coverage")
            arms[arm] = _path(steps)
    for arm, section in (("applied", "summary"), ("withheld", "diagnostics")):
        paths = [pair[arm] for pair in tasks.values()]
        report[section]["paths"] = {
            "tasks": len(paths),
            "base_passed": sum(p["base_passed"] for p in paths),
            "candidate_passed": sum(p["candidate_passed"] for p in paths),
            "lost": sum(p["base_passed"] and not p["candidate_passed"] for p in paths),
            "gained": sum(p["candidate_passed"] and not p["base_passed"] for p in paths),
        }
    report["tasks"] = tasks
