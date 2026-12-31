"""Keep decisions and unattended checks on the same service history."""

from __future__ import annotations

from ..lab.catalog import hash_value
from .core import Run


def histories(report, study, budget, environment, checkpoints, *, panel=None):
    rows = []
    for episode in report["episodes"]:
        steps = list(checkpoints(episode))
        if not steps or all(s.checks["passed"] for s in steps) != episode["passed"]:
            raise ValueError("checkpoint outcomes disagree with the verified history")
        rows.extend(steps)
    policy = report["policy"]
    return Run(
        study,
        report["protocol"],
        budget,
        {"cases": report["cases"]} if panel is None else panel,
        environment,
        {
            "type": "control" if policy is not None else "client",
            "name": policy,
            "source_digest": hash_value(report),
        },
        tuple(rows),
    )


def path_totals(tasks):
    return {
        "tasks": len(tasks),
        "base_passed": sum(t["base_passed"] for t in tasks),
        "candidate_passed": sum(t["candidate_passed"] for t in tasks),
        "both": sum(t["base_passed"] and t["candidate_passed"] for t in tasks),
        "lost": sum(t["base_passed"] and not t["candidate_passed"] for t in tasks),
        "gained": sum(t["candidate_passed"] and not t["base_passed"] for t in tasks),
        "neither": sum(not t["base_passed"] and not t["candidate_passed"] for t in tasks),
    }


def history_summary(rows):
    """Summarize one chronologically ordered list, including any shared opening."""
    return {
        "base_passed": all(r["base"]["checks"]["passed"] for r in rows),
        "candidate_passed": all(r["candidate"]["checks"]["passed"] for r in rows),
        "first_failure": {
            side: next((r["group"] for r in rows if not r[side]["checks"]["passed"]), None)
            for side in ("base", "candidate")
        },
        "first_divergence": next((r["group"] for r in rows if r["first_divergence"]), None),
        "first_result_change": next((r["group"] for r in rows if r["first_result_change"]), None),
        "lost": [r["group"] for r in rows if r["outcome"] == "lost"],
        "gained": [r["group"] for r in rows if r["outcome"] == "gained"],
    }


def summarize(report):
    grouped = {}
    for row in report["cases"].values():
        grouped.setdefault(row["condition"]["task"], []).append(row)
    tasks = {}
    for task, rows in grouped.items():
        rows.sort(key=lambda r: r["condition"]["position"])
        tasks[task] = history_summary(rows)
    report["tasks"] = tasks
    report["summary"]["paths"] = path_totals(tasks.values())
