"""Paired counterfactuals on a fixed, agent-authored installation before day 50."""
from __future__ import annotations

from copy import deepcopy

from .engine import replay
from .panel import manifest
from ..lab.catalog import hash_value

POLICIES = ("hold", "first", "latest")


def intervene(panel, original, policy):
    """Change only the last, post-remount decision. No further calls follow it."""
    if policy not in POLICIES or original["mode"] != "standard":
        raise ValueError("select a day-50 intervention on a standard trace")
    if original["manifest"] != manifest(panel) or set(original["actions"]) != {s.name for s in panel}:
        raise ValueError("source panel mismatch")
    out = {"manifest": manifest(panel), "mode": "standard",
           "label": original["label"] + "/day50-" + policy,
           "parent_sha256": hash_value(original["actions"]), "actions": {}}
    for s in panel:
        log = deepcopy(original["actions"][s.name])
        before = replay(s, log, "standard")
        # Reconstruct observations instead of depending on row ordering or
        # assuming the proposed restore point exists after invalid replies.
        from .engine import trajectory
        steps = iter(log)

        def decide(obs):
            entry = next(steps)
            if hash_value(obs) != entry["observation_sha256"]:
                raise ValueError("intervention would change the history before another decision")
            if obs["day"] != 50:
                return entry["reply"]
            available = [snap["day"] for snap in obs["snapshots"]]
            actions = []
            if available and policy != "hold":
                day = min(available) if policy == "first" else max(available)
                actions.append({"op": "restore", "day": day})
            return {"actions": actions, "note": obs["note"]}

        after = trajectory(s, agent=decide)
        for node, event in before["events"].items():
            rewritten = after["events"][node]
            if event["day"] < 50 and rewritten != event:
                raise ValueError("pre-treatment state changed")
            if event["day"] == 50 and event["pre"] != rewritten["pre"]:
                raise ValueError("intervention did not preserve the remount")
        out["actions"][s.name] = after["actions"]
    return out
