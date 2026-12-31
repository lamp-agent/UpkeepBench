"""Compare autonomous decisions and operating costs at fixed levels of prompting."""

from __future__ import annotations

from collections import defaultdict

from .. import autonomy, services
from ..autonomy.worlds import DAYS, FEES, LIMIT
from ..lab.catalog import hash_value
from . import checkpoints
from .core import Case, Step, _summary

COSTS = (
    "calls",
    "read",
    "asked",
    "credit",
    "extra_question",
    "redundant_read",
    "changed",
)


def _decisions(step):
    # Invalid responses terminate a session. Never include their raw contents.
    for number, call in enumerate(step["calls"], 1):
        invalid = number == len(step["calls"]) and not step["valid"]
        yield Step(
            call["request"], {"action": "invalid"} if invalid else call["action"]
        )


def _cases(episode):
    task = episode["case"]
    service, history, rotation, cue, menu = task.split("/")
    first, second = episode["steps"]
    context = {
        "task": task,
        "service": service,
        "history": history,
        "rotation": int(rotation),
        "cue": cue,
        "menu": menu,
        "owner": first["observation"]["owner"],
        "setting": first["observation"]["setting"],
    }
    parent = None
    for position, step in enumerate((first, second), 1):
        phase = f"day-{step['day']}"
        checks = {
            "passed": step["passed"],
            "valid": step["valid"],
            "authorized_service": not step["unsupported"],
            "delivery_or_required_hold": step["receipt"]["correct"]
            or step["necessary_hold"],
        }
        costs = {k: int(step[k]) for k in COSTS if k != "calls"}
        costs["calls"] = len(step["calls"])
        # No record and no contact means the authorized operation is to
        # preserve the installed value. A lucky guess cannot create an
        # obligation for a later version to repeat the unsupported write.
        preserve = not step["possible"]
        key = task + "/" + phase
        yield Case(
            key,
            phase,
            tuple(_decisions(step)),
            checks,
            costs,
            condition={
                **context,
                "position": position,
                "day": step["day"],
                "job": step["receipt"]["input"],
                "delivery_target": step["goal"],
                "possible": step["possible"],
                "setting_requirement": "preserve" if preserve else "authorized_default",
            },
            parent=parent,
            before={"owner": step["before"]},
            after={"owner": step["after"]},
            target={"owner": step["before"] if preserve else step["target"]},
        )
        parent = key
    last, phase = episode["final"], f"day-{DAYS[-1]}"
    yield Case(
        task + "/" + phase,
        phase,
        (),
        {"passed": last["correct"], "delivered": last["correct"]},
        dict.fromkeys(COSTS, 0),
        parent=parent,
        condition={
            **context,
            "position": 3,
            "day": DAYS[-1],
            "job": last["input"],
            "delivery_target": second["target"],
        },
        evidence=hash_value(second["after"]),
        passive=True,
    )


def as_run(doc):
    verified = autonomy.inspect(doc)
    # The study schedules cases by their tags. Selector list order has no effect.
    selection = {
        k: sorted(v) if isinstance(v, (list, tuple)) else v
        for k, v in verified["selection"].items()
    }
    return checkpoints.histories(
        verified,
        "autonomy",
        {"days": list(DAYS), "credit_per_order": LIMIT, "fees": dict(FEES)},
        {"services": services.fingerprint()},
        _cases,
        panel=selection,
    )


def summarize(report):
    checkpoints.summarize(report)
    by_cue = defaultdict(list)
    tasks = defaultdict(dict)
    for row in report["cases"].values():
        condition = row["condition"]
        key, cue = condition["task"], condition["cue"]
        by_cue[cue].append(row)
        entry = tasks[cue][key] = report["tasks"][key]
        for side in ("base", "candidate"):
            totals = entry.setdefault(side + "_costs", dict.fromkeys(COSTS, 0))
            for name, value in row[side]["costs"].items():
                totals[name] += value
            entry[side + "_efficient"] = (
                entry[side + "_passed"]
                and not totals["extra_question"]
                and not totals["redundant_read"]
            )
    report["by_cue"] = {}
    for cue, rows in by_cue.items():
        paths = tasks[cue].values()
        report["by_cue"][cue] = {
            **_summary(rows),
            "paths": checkpoints.path_totals(paths),
            "base_efficient": sum(t["base_efficient"] for t in paths),
            "candidate_efficient": sum(t["candidate_efficient"] for t in paths),
        }
