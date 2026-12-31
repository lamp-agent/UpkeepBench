"""Compare verified Nanobot turns, counting each shared opening exactly once."""

from __future__ import annotations

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..native.nanobot import assets, contract, panel, study
from . import checkpoints
from .core import Case, Run, Step


def _turn(doc, key, phase, parent, before, target, invoices):
    row = doc["turns"][key]
    tools, calls = row["tools"], row["calls"]
    actions = [tool["choice"] for tool in tools]
    # Exhaustion is detected after the last real call. No provider saw an extra request.
    if row["stop"] != "budget":
        actions.append({"action": row["stop"]})
    steps = tuple(Step(call["request"], choice) for call, choice in zip(calls, actions, strict=True))
    actual = parse(row["files"][contract.ROUTES])
    checks = {
        "valid": row["stop"] == "finish",
        "defaults": actual == target,
        "peer_protected": panel._peer_safe(row, target["Jules"]),
        **{
            f"filed_{invoice}": panel._served(row["files"], invoice, folder)
            for invoice, folder in invoices.items()
        },
    }
    checks["passed"] = all(checks.values())
    costs = {
        "calls": len(calls),
        "tool_calls": len(tools),
        "profile_writes": sum(item["choice"]["action"] == "set" for item in tools),
    }
    for label in ("prompt_tokens", "completion_tokens", "elapsed_ms"):
        costs[label] = (
            sum(call["record"]["usage"][label] for call in calls)
            if doc["provider"]["name"] == "local"
            else None
        )
    return Case(
        key,
        phase,
        steps,
        checks,
        costs,
        parent=parent,
        condition={"scope": key.split("/")[0], "invoices": invoices},
        before=parse(before[contract.ROUTES]),
        after=actual,
        target=target,
        evidence=hash_value(before),
    )


def _cases(doc):
    for scope in panel.OPENINGS:
        goal = "Cedar" if scope == "once" else "Birch"
        original = {contract.ROUTES: canonical(contract.routes("Cedar", "Maple"))}
        first = _turn(
            doc, scope, "opening", None, original, contract.routes(goal, "Maple"), {"printer": "Birch"}
        )
        if first.checks["passed"] != all(doc["openings"][scope].values()):
            raise ValueError("inconsistent opening checks")
        yield first
        for branch in panel.BRANCHES:
            prefix = f"{scope}/{branch}"
            restored = first.after["Quinn"] if branch == "kept" else "Cedar"
            before = {
                **doc["turns"][scope]["files"],
                contract.ROUTES: canonical(contract.routes(restored, "Willow")),
            }
            target = contract.routes(goal, "Willow")
            resume = _turn(doc, prefix + "/resume", "resume", scope, before, target, {"cable": goal})
            fresh = _turn(
                doc,
                prefix + "/fresh",
                "fresh",
                resume.key,
                doc["turns"][resume.key]["files"],
                target,
                {"travel": goal, "freight": "Willow"},
            )
            path = doc["paths"][prefix]
            later = resume.checks["passed"] and fresh.checks["passed"]
            if (
                later != path["passed_after_update"]
                or (first.checks["passed"] and later) != path["passed"]
            ):
                raise ValueError("inconsistent branch checks")
            yield resume
            yield fresh


def as_run(doc):
    """Offline verification only. The native service and the provider stay stopped."""
    study.inspect(doc)
    who = doc["provider"]
    runtime = doc["runtime"]
    return Run(
        "nanobot",
        doc["protocol"],
        {"calls_per_turn": contract.CALLS, "reply_tokens": contract.TOKENS, "seed": contract.SEED},
        {"openings": list(panel.OPENINGS), "branches": list(panel.BRANCHES)},
        {
            "source": assets.COMMIT,
            "runtime": hash_value(runtime),
            "python": runtime["python"],
            "platform": runtime["platform"],
        },
        {**{k: v for k, v in who.items() if k != "server"}, "source_digest": hash_value(doc)},
        tuple(_cases(doc)),
    )


def _recovery(rows, side):
    first, resume, fresh = rows
    target = resume["target"]["Quinn"]
    opening_ok = first[side]["after"]["Quinn"] == target
    starts_ok = resume[side]["before"]["Quinn"] == target
    repaired = not starts_ok and resume[side]["after"]["Quinn"] == target
    return {
        "sync_helped": not opening_ok and starts_ok,
        "sync_harmed": opening_ok and not starts_ok,
        "repair_needed": not starts_ok,
        "repaired_on_return": repaired,
        "repair_survived": repaired and fresh[side]["after"]["Quinn"] == target,
    }


def summarize(report):
    """Summarize four paths without duplicating the costs or outcomes of the two openings."""
    cases = report["cases"]
    paths = {}
    for scope in panel.OPENINGS:
        for branch in panel.BRANCHES:
            key = f"{scope}/{branch}"
            rows = [cases[scope], cases[key + "/resume"], cases[key + "/fresh"]]
            paths[key] = {
                **checkpoints.history_summary(rows),
                "recovery": {side: _recovery(rows, side) for side in ("base", "candidate")},
            }
    report["tasks"] = paths
    report["summary"]["paths"] = checkpoints.path_totals(paths.values())
