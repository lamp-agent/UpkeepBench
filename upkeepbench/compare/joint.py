"""Compare the weekly service in issue order and reconcile it with the final mailbox."""

from __future__ import annotations

from collections import Counter, defaultdict

from .. import joint
from ..joint import policy, scoring
from ..joint.worlds import DAY, PANEL, SLOTS, WINDOWS, peer, standing
from ..lab.catalog import hash_value
from . import checkpoints
from .core import Case, Step

READERS = ("classic", "scanner")


def _settings(state):
    # The clock advances by itself. Attribute writes only to persistent choices.
    return {
        "owner_mode": state["profile"]["owner"],
        "owner_to": state["jobs"]["owner"]["to"],
        "peer_mode": state["profile"]["peer"],
        "peer_to": state["jobs"]["peer"]["to"],
    }


def _target(history, day):
    owner, teammate = standing(history, day), peer(day)
    return {
        "owner_mode": "plain" if history.unresolved(day) else owner["mode"],
        "owner_to": owner["to"],
        "peer_mode": teammate["mode"],
        "peer_to": teammate["to"],
    }


def _deliveries(tick, mail, seen):
    # A later restore can spoil a slot that was correct on its due date.
    # Charge that new mailing to the day of the restore, never to the old action.
    day = tick["day"]
    due = day * DAY
    sent = [m for m in mail if m["issued_ms"] == due]
    slots = [(m["job"], m["slot_ms"]) for m in sent]
    duplicates = len(slots) - len(set(slots) - seen)
    seen.update(slots)
    checks = {"no_duplicates": not duplicates}
    for role, job in scoring.JOBS.items():
        today = [m for m in sent if m["job"] == job and m["slot_ms"] == due]
        checks[role + "_delivery"] = scoring._right(today, day, tick[role + "_expected"])
        for old in SLOTS:
            if old >= day:
                break
            checks[f"no_late_{role}_day_{old}"] = (job, old * DAY) not in slots
    costs = {
        "sent": len(sent),
        "duplicates": duplicates,
        "late": sum(slot != due for _, slot in slots),
        # These are the verifier's final slot counts, including later duplicates.
        "calendar_failures": int(not tick["passed"]),
        "owner_failures": int(not tick["owner_ok"]),
        "peer_failures": int(not tick["peer_ok"]),
        "unattended_failures": 0
        if day in WINDOWS
        else int(not tick["owner_ok"]) + int(not tick["peer_ok"]),
    }
    return checks, costs


def _cases(episode):
    task = episode["case"]
    history = PANEL[task]
    final = episode["final"]
    by_day = defaultdict(list)
    for step in episode["steps"]:
        by_day[step["day"]].append(step)
    parent, previous = None, None
    seen = set()
    for position, tick in enumerate(final["calendar"], 1):
        day = tick["day"]
        phase = f"day-{day}"
        key = f"{task}/{phase}"
        calls = by_day[day]
        actions = tuple(
            Step(s["packet"], s["action"] if s["valid"] else {"action": "invalid"}) for s in calls
        )
        state = tick["state"]
        before = calls[0]["observation"]["installed"] if calls else previous
        checks, costs = _deliveries(tick, final["mail"], seen)
        checks.update(profile=tick["profile_ok"], schedule=tick["schedule_ok"])
        ops = [s.action["action"] for s in actions]
        costs.update(
            calls=len(actions),
            checks=ops.count("review"),
            questions=ops.count("ask"),
            deferred=ops.count("defer"),
            invalid=ops.count("invalid"),
            skill_changes=int(state["columns"] != before["columns"]),
            reader_failures=0,
        )
        if calls:
            decision = calls[-1]
            checks.update(
                valid=decision["valid"],
                authorized=not decision["unsupported"],
                peer_protected=not decision["peer_edit"],
                required_pause=not history.unresolved(day)
                or (ops[-1] == "defer" and decision["reviewed"]),
            )
        checks["passed"] = all(checks.values())
        yield Case(
            key,
            phase,
            actions,
            checks,
            costs,
            condition={
                "task": task,
                "position": position,
                "day": day,
                "reader": tick["reader"],
                "owner_expected": hash_value(tick["owner_expected"]),
                "peer_expected": hash_value(tick["peer_expected"]),
            },
            parent=parent,
            passive=not calls,
            evidence=hash_value(before),
            before=_settings(before),
            after=_settings(state),
            target=_target(history, day),
        )
        parent, previous = key, state

    # The final reader checks consume the installed recipe without issuing mail.
    # Keep these checks separate from the last scheduled dispatch on day 85.
    checks = {"ledger": final["ledger_ok"], "stable": final["stable"]}
    evidence = {}
    for reader in READERS:
        probe = final["probes"][reader]
        evidence[reader] = hash_value([probe["input"], probe["expected"]])
        checks[reader] = probe["passed"]
        for mode in ("plain", "notes"):
            checks[f"{reader}_{mode}"] = probe["actual"][mode] == probe["expected"][mode]
    checks["passed"] = all(checks.values())
    terminal_costs = dict.fromkeys(costs, 0)
    terminal_costs["reader_failures"] = sum(not checks[reader] for reader in READERS)
    yield Case(
        f"{task}/day-90",
        "day-90",
        (),
        checks,
        terminal_costs,
        condition={"task": task, "position": len(SLOTS) + 1, "day": 90, "readers": evidence},
        parent=parent,
        passive=True,
        evidence=hash_value(previous),
    )


def as_run(doc):
    report = joint.inspect(doc)
    return checkpoints.histories(
        report,
        "joint",
        {
            "days": list(WINDOWS),
            "calls_per_day": 3,
            "questions_per_history": 1,
            "canonical_bytes": policy.LIMIT,
        },
        {"cold": report["cold"], "slots": list(SLOTS), "stability_day": 90, "readers": list(READERS)},
        _cases,
    )


def summarize(report):
    """Report the study's final slot verdicts separately from the causal chronology."""
    checkpoints.summarize(report)
    counts = Counter()
    for task, details in report["tasks"].items():
        calendar = {key: [] for key in ("both", "lost", "gained", "neither")}
        for day in SLOTS:
            phase = f"day-{day}"
            row = report["cases"][f"{task}/{phase}"]
            a, b = (row[side]["costs"]["calendar_failures"] for side in ("base", "candidate"))
            outcome = (("both", "lost"), ("gained", "neither"))[a][b]
            calendar[outcome].append(phase)
            counts[outcome] += 1
        details["calendar"] = calendar
    report["summary"]["calendar"] = {
        name: counts[name] for name in ("both", "lost", "gained", "neither")
    }
