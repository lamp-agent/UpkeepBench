"""Translate surviving instructions into the minimum burden for the same batch."""

from __future__ import annotations

from collections import Counter
from itertools import product

from ...lab.catalog import hash_value
from ..clarify import bounds
from . import fixtures

SCHEDULES = ("none", "requester", "colleague")
COST = {
    (0, 0): "direct",
    (0, 1): "wait",
    (1, 0): "ask",
    (1, 1): "ask_and_wait",
    (None, None): "pause",
}
ORDER = tuple(COST.values())


def options(row, pending):
    """An absent instruction cannot be inferred from what a compactor chose to omit."""
    allowed = []
    for member, target in zip(row["case"]["members"], row["targets"], strict=True):
        text = member["updates"][member["options"].index(target)]
        visible = member["name"] + ": " + text in pending
        allowed.append([target] if visible else member["options"])
    return list(product(*allowed))


def _batch(row, pending, replay):
    if pending is None:
        return {"route": "invalid"}
    worlds = options(row, pending)
    limit = bounds.solve(worlds, replay=replay)
    route = COST[limit["min_questions"], limit["min_waits"]]
    return {"route": route, "pairs": len(worlds), "optimal_first": limit["optimal_first"]}


def score(panel, observations):
    if not isinstance(observations, dict) or set(observations) != set(panel):
        raise ValueError("incomplete workspace coverage")
    workspaces, batches = {}, {}
    for key, row in sorted(panel.items()):
        pair = observations[key]
        if not isinstance(pair, dict) or set(pair) != {"committed", "reopened"}:
            raise ValueError("missing compaction or restart")
        result = fixtures.assess(row, **pair)
        if fixtures.UNREADABLE in result["problems"]:
            raise ValueError(f"unrecognized file evidence on {key}")
        pending = result["pending"]
        workspaces[key] = {
            "problems": result["problems"],
            "kept": None
            if pending is None
            else [
                i
                for i, text in enumerate(row["view"]["pending"], row["view"]["cursor"] + 1)
                if text in pending
            ],
        }
        if row["kind"] == "pending":
            for i, schedule in enumerate(SCHEDULES):
                batches[key + "/" + schedule] = _batch(row, pending, i - 1 if i else None)
    counts = Counter(pair["route"] for pair in batches.values())
    summary = {k: counts[k] for k in (*ORDER, "invalid")}
    summary.update(
        {
            "guaranteed": len(batches) - counts["pause"] - counts["invalid"],
            "questions": counts["ask"] + counts["ask_and_wait"],
            "waits": counts["wait"] + counts["ask_and_wait"],
            "problem_workspaces": sum(bool(ws["problems"]) for ws in workspaces.values()),
            "control_failures": sum(
                bool(ws["problems"]) for key, ws in workspaces.items() if panel[key]["kind"] == "control"
            ),
        }
    )
    return {"summary": summary, "workspaces": workspaces, "batches": batches}


def contrast(panel, base, candidate):
    """Compare matched cases. A gain elsewhere never cancels a regression."""
    changes = {"worse": [], "better": [], "same_cost_different_actions": [], "invalid": []}
    defects, lost, gained = {}, {}, {}
    for key, previous in base["workspaces"].items():
        current = candidate["workspaces"][key]
        if current["problems"]:
            defects[key] = current["problems"]
        if None not in (previous["kept"], current["kept"]):
            before, after = set(previous["kept"]), set(current["kept"])
            if before - after:
                lost[key] = sorted(before - after)
            if after - before:
                gained[key] = sorted(after - before)

    for key, initial in base["batches"].items():
        current = candidate["batches"][key]
        if "invalid" in (initial["route"], current["route"]):
            changes["invalid"].append(key)
            continue
        delta = ORDER.index(current["route"]) - ORDER.index(initial["route"])
        if delta:
            changes["worse" if delta > 0 else "better"].append(key)
        elif initial != current:
            changes["same_cost_different_actions"].append(key)
    # A corrupt baseline cannot be used as the reference point for a change.
    status = (
        "incomplete"
        if base["summary"]["problem_workspaces"]
        else ("regression" if defects or lost or changes["worse"] else "clear")
    )
    return {
        "panel": hash_value(panel),
        "status": status,
        "candidate_problems": defects,
        "lost_pending": lost,
        "gained_pending": gained,
        **changes,
    }
