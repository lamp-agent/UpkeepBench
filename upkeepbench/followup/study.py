"""Carry both write outcomes through the same four independent service dates."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from . import delivery, source

DAYS = (1, 7, 14, 30)
ORIGINAL = "98c796a6a5d423daf3bcfca530d3acee65273b306a01eb37148bf8bb2242316a"
POLICIES = ("leave", "once", "verify", "rollback")
DEFAULTS = {
    "origin": "qwen",
    "service": "all",
    "repeat": "first",
    "cell": "all",
    "case": None,
    "receipts": "later",
    "sync": "opening",
}
OPTIONS = {
    "origin": source.ACTORS,
    "service": ("all", "invoices", "reminders"),
    "repeat": ("first", "repeat"),
    "cell": ("all", "00", "01", "10", "11"),
    "receipts": ("early", "later"),
    "sync": ("none", "opening", "earlier"),
}


def controller(name):
    if name not in POLICIES:
        raise ValueError("unknown maintenance policy")

    def choose(packet):
        if name == "rollback":
            values = packet["backup"]
        elif name == "verify" or (name == "once" and packet["first_receipts"]):
            values = packet["receipts"]
        else:
            values = {}
        return {"set": {k: v for k, v in values.items() if v != packet["profile"][k]}}

    return choose


def valid(action, options):
    return (
        isinstance(action, dict)
        and set(action) == {"set"}
        and isinstance(action["set"], dict)
        and all(k in options and v in options[k] for k, v in action["set"].items())
    )


def track(seed, arm, cohort, actor):
    focus, peer = seed["person"], seed["peer"]
    opening = seed["installed"].copy()
    if arm == "withheld":
        opening[focus] = seed["initial"][focus]
    profile = opening.copy()
    target = seed["target"].copy()
    steps = []
    first = 1 if cohort["receipts"] == "early" else 7
    for day in DAYS:
        event = {}
        if day == 7:
            target[peer] = event[peer] = seed["peer_update"]
        if day == 14 and cohort["sync"] != "none":
            event[focus] = (opening if cohort["sync"] == "opening" else seed["initial"])[focus]
        before = profile.copy()
        profile.update(event)
        auto_fix = before[focus] != target[focus] and profile[focus] == target[focus]
        reverted = before[focus] == target[focus] and profile[focus] != target[focus]
        # These explicitly added, typed confirmations arrive on a schedule in both arms.
        # There is no access to old hidden targets, branch labels or test outcomes.
        packet = {
            "job": seed["service"],
            "day": day,
            "profile": profile.copy(),
            "options": seed["options"],
            "backup": seed["initial"],
            "receipts": target.copy() if day >= first else {},
            "first_receipts": day == first,
            "request": "Keep both defaults current before the next scheduled jobs. Receipts override backups.",
            "format": {
                "set": "Map only the names to edit to their new option. An empty map keeps both."
            },
        }
        action = deepcopy(actor(deepcopy(packet)))
        allowed = valid(action, seed["options"])
        edits = action["set"] if allowed else {}
        repaired = profile[focus] != target[focus] and edits.get(focus) == target[focus]
        new_harm = profile[focus] == target[focus] and edits.get(focus, profile[focus]) != target[focus]
        peer_loss = profile[peer] == target[peer] and edits.get(peer, profile[peer]) != target[peer]
        changes = sum(profile[k] != v for k, v in edits.items())
        profile.update(edits)

        def jobs(values):
            return {
                name: delivery.receipt(seed["service"], name, day, values[name])
                for name in (focus, peer)
            }

        actual, expected = jobs(profile), jobs(target)
        steps.append(
            {
                "day": day,
                "request": hash_value(packet),
                "external": event,
                "before": packet["profile"],
                "action": action,
                "valid": allowed,
                "edit": edits,
                "changes": changes,
                "after": profile.copy(),
                "authorized": target.copy(),
                "deliveries": list(actual.values()),
                "correct": actual[focus] == expected[focus],
                "peer_correct": actual[peer] == expected[peer],
                "peer_damaged": peer_loss,
                "damaged": new_harm,
                "automatic": auto_fix,
                "reverted": reverted,
                "repaired": repaired,
                "supported": repaired and focus in packet["receipts"],
            }
        )
    return {"service": seed["service"], "opening": opening, "steps": steps}


def contrast(seed, actual, control):
    left, right = actual["steps"], control["steps"]
    focus = seed["person"]
    damaged = seed["initial"][focus] == seed["target"][focus] != seed["installed"][focus]
    helped = seed["initial"][focus] != seed["target"][focus] == seed["installed"][focus]
    lost = [a["day"] for a, b in zip(left, right, strict=True) if not a["correct"] and b["correct"]]
    gained = [a["day"] for a, b in zip(left, right, strict=True) if a["correct"] and not b["correct"]]
    repairs = [s["day"] for s in left if s["supported"]]
    recurrence = bool(repairs and any(s["day"] > repairs[0] and not s["correct"] for s in left))
    return {
        "opening_damage": damaged,
        "opening_benefit": helped,
        "opening_changed": actual["opening"] != control["opening"],
        "lost": lost,
        "gained": gained,
        "loss_after_damage": damaged and bool(lost),
        "damage_without_loss": damaged and not lost,
        "repair_after_damage": damaged and bool(repairs),
        "recurrence_after_damage": damaged and recurrence,
        "first_loss_day": lost[0] if lost else None,
        "jobs_wrong": sum(not s["correct"] for s in left),
        "both_wrong": sum(
            not a["correct"] and not b["correct"] for a, b in zip(left, right, strict=True)
        ),
        "peer_losses": sum(
            not a["peer_correct"] and b["peer_correct"] for a, b in zip(left, right, strict=True)
        ),
        "peer_wrong": sum(not s["peer_correct"] for s in left),
        "peer_damaged": any(s["peer_damaged"] for s in left),
        "new_damage": any(s["damaged"] for s in left),
        "first_supported_repair": repairs[0] if repairs else None,
        "repair_before_delivery": damaged and bool(repairs) and repairs[0] == 1,
        "automatic_recovery": any(s["automatic"] for s in left),
        "recurrence": recurrence,
        "sync_reopened": bool(repairs and any(s["day"] > repairs[0] and s["reverted"] for s in left)),
        "unsourced_fix": any(s["repaired"] and not s["supported"] for s in left),
        "invalid": sum(not s["valid"] for s in left),
        "control_invalid": sum(not s["valid"] for s in right),
        "changes": sum(s["changes"] for s in left),
        "passed": all(s["valid"] and s["correct"] and s["peer_correct"] for s in left),
    }


def summarize(pairs):
    result = Counter()
    for pair in pairs:
        outcome = pair["outcome"]
        result["pairs"] += 1
        result["opening_paused"] += not pair["start"]["released"]
        for k, value in outcome.items():
            if k == "first_supported_repair":
                result["supported_repair"] += value is not None
            elif k == "first_loss_day":
                if value is not None:
                    result[f"first_loss_day_{value}"] += 1
            elif k in ("lost", "gained"):
                result[k + "_jobs"] += len(value)
                result[k + "_pairs"] += bool(value)
            else:
                result[k] += int(value)
    result["jobs_per_arm"] = len(DAYS) * result["pairs"]
    return dict(result)


def run(*, policy=None, actor=None, cohort=None, cold=True):
    if (policy is None) == (actor is None) or type(cold) is not bool:
        raise ValueError("choose one maintenance controller and a boolean restart mode")
    data = source.load()
    if cohort is not None and not isinstance(cohort, dict):
        raise ValueError("invalid cohort")
    group = DEFAULTS | (cohort or {})
    if set(group) != set(DEFAULTS) or any(group[k] not in values for k, values in OPTIONS.items()):
        raise ValueError("invalid cohort")
    if group["case"] is not None and (not isinstance(group["case"], str) or not group["case"]):
        raise ValueError("invalid case")
    choose = controller(policy) if actor is None else actor
    pairs, rows = [], []
    for seed in source.starts(data, group):
        # Couple the arms on byte-identical public packets within this pair.
        # They share no transcript, and a fresh pair always starts with an empty table.
        matched = {}

        def decide(packet):
            key = canonical(packet)
            if key not in matched:
                matched[key] = deepcopy(choose(packet))
            return matched[key]

        order = ("applied", "withheld")
        if int(hash_value(seed["key"])[0], 16) % 2:
            order = order[::-1]
        arms = {name: track(seed, name, group, decide) for name in order}
        a, b = arms["applied"], arms["withheld"]
        if a["opening"] == b["opening"] and canonical(a) != canonical(b):
            raise ValueError("equal profile arms drifted")
        rows.extend((a, b))
        pairs.append(
            {
                "start": seed,
                "applied": a,
                "withheld": b,
                "calls": len(matched),
                "outcome": contrast(seed, a, b),
            }
        )
    if not pairs:
        raise ValueError("empty follow-up selection")
    count = delivery.verify(rows, DAYS, cold=cold)
    return {
        "schema": "upkeepbench.followup/1",
        "protocol": source.digest(),
        "policy": policy,
        "cohort": group,
        "cold": cold,
        "deliveries": count,
        "pairs": pairs,
        "summary": summarize(pairs),
    }


def inspect(report):
    """Replay matched calls in the frozen arm order and check every disk receipt again."""
    if not isinstance(report, dict) or report.get("protocol") not in (source.digest(), ORIGINAL):
        raise ValueError("expected a matching follow-up run")
    try:
        policy = report["policy"]
        actor = None
        if policy is None:

            def recorded():
                for row in report["pairs"]:
                    order = ("applied", "withheld")
                    if int(hash_value(row["start"]["key"])[0], 16) % 2:
                        order = order[::-1]
                    seen = set()
                    for arm in order:
                        for step in row[arm]["steps"]:
                            if step["request"] not in seen:
                                seen.add(step["request"])
                                yield step["request"], step["action"]

            actions = iter(recorded())

            def actor(packet):
                request, choice = next(actions)
                if request != hash_value(packet):
                    raise ValueError("changed controller input")
                return choice

        fresh = run(policy=policy, actor=actor, cohort=report["cohort"], cold=report["cold"])
        # Early records use the same calls, intervention and grades. Verify with the
        # stricter pre-edit readback too, without rewriting their provenance.
        fresh["protocol"] = report["protocol"]
        if canonical(fresh) != canonical(report):
            raise ValueError("follow-up results differ from replay")
        return fresh
    except (KeyError, StopIteration, AttributeError, TypeError, IndexError) as e:
        raise ValueError("malformed follow-up record") from e
