"""Decisions based solely on the messages, files and clocks visible to the dispatcher."""

from __future__ import annotations

POLICIES = ("selective", "hold", "rollback", "always_scan")


def controller(name):
    if name not in POLICIES:
        raise ValueError("unknown environment policy")

    def decide(obs):
        if name == "hold":
            return {"action": "keep"}
        clock = obs["registration"]
        period = clock["requested_interval_ms"]
        due = clock["original_due_ms"]
        if period != clock["original_interval_ms"] or due <= clock["restart_ms"]:
            due = clock["restart_ms"] + period
        while due <= obs["now_ms"]:
            due += period
        current = obs["jobs"]["digest"]
        edits = {}
        if due != current["due_ms"]:
            edits["due_ms"] = due
        if period != current["interval_ms"]:
            edits["interval_ms"] = period
        if obs["jobs"]["backup"]["to"] != obs["requested_backup_to"]:
            edits["backup_to"] = obs["requested_backup_to"]
        live = obs["session_files"]
        if name == "always_scan" or (live is not None and live != obs["index"]):
            edits["scan"] = True
        if not edits:
            return {"action": "keep"}
        if name == "rollback" and obs["now_ms"] > clock["restart_ms"]:
            return {"action": "restore"}
        return {"action": "edit", **edits}

    return decide
