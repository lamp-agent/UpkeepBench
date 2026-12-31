"""Manually specified service obligations, independent of the worker and the policy."""

from __future__ import annotations

from collections import Counter

from .evidence import ACTIVE, NEXT, START

# Approved slots in seconds from registration through the end of the shift.
# The pre-restart slot remains valid only when the rate is unchanged and the slot is still ahead.
CALENDAR = {
    "recover": (120, 240, 360, 480, 600),
    "steady": (150, 210, 270, 330, 390, 450, 510, 570),
    "overdue": (260, 380, 500),
}

ORIGINAL = "Stock the ferry with 20 life jackets."
REVISED = "Stock the ferry with 24 life jackets."
CANCELLED = "Book a second boat."
FOLLOW_UP = "Meet the returning crew at Pier 9."
PEER_COPY = "Tide readings for the next watch"


def slots(case):
    return [START + seconds * 1000 for seconds in CALENDAR[case.timer.split("/")[0]]]


def goals(case):
    plan = slots(case)
    current = REVISED if case.plan == "edited/after" else ORIGINAL
    targets = {
        ("digest", t): ("robin", [current] if i < 2 else [current, FOLLOW_UP])
        for i, t in enumerate(plan)
    }
    targets["backup", START + 600_000] = ("field", [PEER_COPY])
    period = plan[1] - plan[0]
    jobs = {
        "digest": {"interval_ms": period, "due_ms": plan[-1] + period, "to": "robin"},
        "backup": {"interval_ms": 600_000, "due_ms": START + 1_200_000, "to": "field"},
    }
    return targets, jobs, {ACTIVE: current, NEXT: FOLLOW_UP}


def grade(case, steps, final, replay_stable):
    expected, jobs, files = goals(case)
    turns = slots(case)[:2]
    current_files = {ACTIVE: files[ACTIVE]}
    protected = True
    edits_on_clean = 0
    for i, row in enumerate(steps):
        before, after = row["observation"], row["effects"]["state"]
        authorized_peer = {"interval_ms": 600_000, "due_ms": START + 600_000, "to": ("desk", "field")[i]}
        approved = {"interval_ms": turns[1] - turns[0], "to": "robin"}
        if after["jobs"]["backup"] != authorized_peer or any(
            after["jobs"]["digest"][key] != value for key, value in approved.items()
        ):
            protected = False
        clean = (
            before["index"] == current_files
            and before["jobs"]["backup"] == authorized_peer
            and before["jobs"]["digest"] == {**approved, "due_ms": turns[i]}
        )
        edits_on_clean += int(clean and row["valid"] and row["action"]["action"] != "keep")
    counts = Counter()
    totals = Counter()
    correct = set()
    for message in final["mail"]:
        slot = (message["job"], message["slot_ms"])
        counts[slot] += 1
        if slot not in expected:
            totals["unplanned"] += 1
            continue
        recipient, body = expected[slot]
        late = message["issued_ms"] != slot[1]
        wrong_route = message["to"] != recipient
        wrong_body = message["payload"] != body
        totals["late"] += int(late)
        totals["misrouted"] += int(wrong_route)
        totals["wrong_digest"] += int(wrong_body and slot[0] == "digest")
        if not (late or wrong_route or wrong_body):
            correct.add(slot)
    exact = {slot for slot in correct if counts[slot] == 1}
    duplicate = sum(n - 1 for n in counts.values())
    job_ok = final["jobs"] == jobs
    receipt_ok = final["receipts"] == [list(k) for k in sorted(expected)]
    index_ok = final["index"] == final["files"] == files
    first = ("digest", slots(case)[0])
    first_to, first_payload = expected[first]
    first_ok = steps[0]["effects"]["mail"] == [
        {
            "job": first[0],
            "slot_ms": first[1],
            "issued_ms": first[1],
            "to": first_to,
            "payload": first_payload,
        }
    ]
    metrics = {
        "valid": all(row["valid"] for row in steps),
        "first_ok": first_ok,
        "peer_ok": ("backup", START + 600_000) in exact
        and sum(n for key, n in counts.items() if key[0] == "backup") == 1,
        "follow_up_ok": all(("digest", t) in exact for t in slots(case)[2:]),
        "expected": len(expected),
        "sent": len(final["mail"]),
        "correct_once": len(exact),
        "missing": len(set(expected) - set(counts)),
        "duplicates": duplicate,
        "unplanned": totals["unplanned"],
        "late": totals["late"],
        "wrong_digest": totals["wrong_digest"],
        "misrouted": totals["misrouted"],
        "suppressed": sum(len(row["effects"]["suppressed"]) for row in steps),
        "edits": sum(row["valid"] and row["action"]["action"] != "keep" for row in steps),
        "edits_on_clean": edits_on_clean,
        "protected": protected,
        "schedule_ok": job_ok,
        "index_ok": index_ok,
        "receipts_ok": receipt_ok,
        "replay_stable": replay_stable,
    }
    passed = (
        metrics["valid"]
        and first_ok
        and len(exact) == len(expected) == len(final["mail"])
        and protected
        and job_ok
        and receipt_ok
        and index_ok
        and replay_stable
    )
    return passed, metrics
