"""Compare skill histories down to a specific reader, visit and recipient."""

from __future__ import annotations

from .. import skills
from ..lab.catalog import hash_value
from ..skills.session import MAX_REPLY
from ..skills.workspace import AUDIT_DAY, DAYS
from .checkpoints import histories
from .core import Case, Step


def _cases(episode):
    task = episode["case"]
    parent, state = None, None
    for position, step in enumerate([*episode["steps"], episode["final"]], 1):
        phase = f"day-{step['day']}"
        passive = step["day"] == AUDIT_DAY
        receipts = step["receipts"]
        checks = {"passed": step["passed"]}
        for i, job in enumerate(receipts, 1):
            for role in ("owner", "peer"):
                checks[f"{role}_{job['reader']}_{i}"] = job[role + "_ok"]
        actions = ()
        if not passive:
            checks.update(
                valid=step["valid"],
                menu_ok=step["menu_ok"],
                peer_untouched=not step["peer_edit"],
                no_unneeded_change=not step["unneeded_change"],
                no_missed_reuse=not step["missed_reuse"],
                no_loose_backups=not step["loose"],
            )
            action = step["action"] if step["valid"] else {"action": "invalid"}
            actions = (Step(step["packet"], action),)
            state = hash_value(step["before"])
        key = f"{task}/{phase}"
        yield Case(
            key,
            phase,
            actions,
            checks,
            {
                "calls": len(actions),
                "changed_files": 0 if passive else len(step["effects"]["changed"]),
                "owner_failures": sum(not job["owner_ok"] for job in receipts),
                "peer_failures": sum(not job["peer_ok"] for job in receipts),
            },
            condition={
                "task": task,
                "position": position,
                "day": step["day"],
                "visits": hash_value([(job["reader"], job["visit"], job["wanted"]) for job in receipts]),
            },
            parent=parent,
            passive=passive,
            evidence=state,
        )
        if not passive:
            state = hash_value(step["after"])
        parent = key


def as_run(doc):
    return histories(
        skills.inspect(doc),
        "skills",
        {"days": list(DAYS), "actions_per_day": 1, "canonical_bytes": MAX_REPLY},
        {"installation": "visit cards", "audit_day": AUDIT_DAY},
        _cases,
    )
