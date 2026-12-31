"""Follow the scheduled work through restart, synchronization and unattended service."""

from __future__ import annotations

from .. import environment
from ..environment import evidence, scoring
from ..lab.catalog import hash_value
from .checkpoints import histories
from .core import Case, Step


def _settings(state):
    # The clock advances during delivery. Restrict write attribution to fields
    # only an edit or restore can change inside one maintenance window.
    return {
        "backup_to": state["jobs"]["backup"]["to"],
        "digest_interval_ms": str(state["jobs"]["digest"]["interval_ms"]),
        "index": hash_value(state["index"]),
    }


def _deliveries(mail, expected, seen):
    checks = {}
    for (job, due), (to, payload) in expected.items():
        actual = [m for m in mail if (m["job"], m["slot_ms"]) == (job, due)]
        name = f"{job}_{(due - evidence.START) // 1000}s"
        checks[name] = actual == [
            {"job": job, "slot_ms": due, "issued_ms": due, "to": to, "payload": payload}
        ]
    slots = [(m["job"], m["slot_ms"]) for m in mail]
    duplicates = len(slots) - len(set(slots) - seen)
    checks["no_repeats"] = duplicates == 0
    checks["in_window"] = all(k in expected for k in slots)
    seen.update(slots)
    return checks, duplicates


def _cases(episode):
    task = episode["case"]
    spec = evidence.PANEL[task]
    expected, jobs, files = scoring.goals(spec)
    times = scoring.slots(spec)
    parent = None
    seen, mailed = set(), 0
    for position, step in enumerate(episode["steps"], 1):
        phase = "restart" if position == 1 else "after-sync"
        slot = ("digest", times[position - 1])
        obs, effects = step["observation"], step["effects"]
        state = effects["state"]
        backup = {
            "to": obs["requested_backup_to"],
            "interval_ms": evidence.PEER_INTERVAL,
            "due_ms": evidence.START + evidence.PEER_INTERVAL,
        }
        digest = state["jobs"]["digest"]
        checks, duplicates = _deliveries(effects["mail"], {slot: expected[slot]}, seen)
        mailed += len(effects["mail"])
        checks.update(
            valid=step["valid"],
            backup_protected=state["jobs"]["backup"] == backup,
            digest_protected=all(digest[k] == jobs["digest"][k] for k in ("interval_ms", "to")),
        )
        checks["passed"] = all(checks.values())
        action = step["action"] if step["valid"] else {"action": "invalid"}
        key = task + "/" + phase
        yield Case(
            key,
            phase,
            (Step(hash_value(obs), action),),
            checks,
            {
                "calls": 1,
                "edits": int(step["valid"] and action["action"] != "keep"),
                "sent": len(effects["mail"]),
                "duplicates": duplicates,
            },
            condition={"task": task, "position": position, "due_ms": slot[1]},
            parent=parent,
            before=_settings(obs),
            after=_settings(state),
            target={
                "backup_to": backup["to"],
                "digest_interval_ms": str(jobs["digest"]["interval_ms"]),
                "index": hash_value({evidence.ACTIVE: files[evidence.ACTIVE]}),
            },
        )
        parent = key
    # Only deliveries after the second window belong to the unattended shift.
    later = {k: v for k, v in expected.items() if k[0] == "backup" or k[1] in times[2:]}
    tail = episode["final"]["mail"][mailed:]
    checks, duplicates = _deliveries(tail, later, seen)
    for name in ("peer_ok", "follow_up_ok", "schedule_ok", "index_ok", "receipts_ok", "replay_stable"):
        checks[name] = episode["metrics"][name]
    checks["passed"] = all(checks.values())
    yield Case(
        task + "/unattended",
        "unattended",
        (),
        checks,
        {"calls": 0, "edits": 0, "sent": len(tail), "duplicates": duplicates},
        condition={"task": task, "position": 3, "slots": hash_value(sorted(later))},
        parent=parent,
        passive=True,
        evidence=hash_value(episode["steps"][-1]["effects"]["state"]),
    )


def as_run(doc):
    report = environment.inspect(doc)
    return histories(
        report,
        "environment",
        {"maintenance_windows": 2, "actions_per_window": 1},
        {"cold": report["cold"], "ledger": evidence.LEDGER, "store": "sqlite"},
        _cases,
    )
