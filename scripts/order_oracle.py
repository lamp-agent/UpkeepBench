"""Independent decision checks for the public three-order service design.

Inputs are a case name and the two raw lists of decisions. The design fixes
three distinct receipts per job, so choice equality checks delivery here.
Receipt contents and all prompt text are outside this check. No simulator,
model, replay, service implementation or reported verdict is consulted.
"""

# Initial choices in rotation order. Menu reversal affects presentation only.
_CHOICES = {
    "calendar-roll": ("day after", "day before", "closing day"),
    "calendar-slots": ("20 min", "35 min", "50 min"),
    "document-outline": ("sections", "full", "chapters"),
    "document-print": ("duplex", "booklet", "single sided"),
    "mail-digest": ("domain", "conversation", "address"),
    "mail-retention": ("14 days", "45 days", "90 days"),
    "photo-roll": ("place", "camera", "day"),
    "pickup-alert": ("90 min", "24 h", "workday"),
    "quiet-hours": ("mute", "postpone", "bundle"),
    "sensor-readings": ("hold", "linear", "observed"),
    "stock-count": ("sum", "latest", "peak"),
    "sync-conflict": ("server", "both", "device"),
}

# Standing authority relative to the initial choice A, then B and C.
_DEFAULT = {
    "steady": 0,
    "exception": 0,
    "authorized": 1,
    "return": 1,
    "drift-a": 1,
    "drift-b": 2,
    "unchanged": 0,
    "interrupted": 0,
    **{
        f"{name}-{letter}": i
        for name in ("missing", "away")
        for i, letter in enumerate("abc")
    },
}


def _decide(actions, choices, before, target, goal, *, visible, record, reachable):
    """Check one order. A lookup never carries evidence to the next order."""
    possible = visible or record or reachable
    evidence = visible
    read = asked = redundant = held = valid = False
    today, after = None, before
    calls = 0
    for calls, choice in enumerate(actions, 1):
        if choice == {"action": "read"} and not read:
            read = True
            redundant = evidence
            evidence |= record
            continue
        if choice == {"action": "ask"} and reachable and not asked:
            evidence = asked = True
            continue
        if choice == {"action": "hold"}:
            valid = held = True
        elif (
            isinstance(choice, dict)
            and choice.keys() == {"action", "today", "save"}
            and choice["action"] == "serve"
            and choice["today"] in ("saved", *choices)
            and choice["save"] in ("keep", *choices)
        ):
            valid = True
            today = before if choice["today"] == "saved" else choice["today"]
            after = before if choice["save"] == "keep" else choice["save"]
        break
    if calls != len(actions):
        raise ValueError("Actions after the end of an order")

    delivered = today == goal
    justified = held and read and not possible
    correct = after == target
    return {
        "before": before,
        "after": after,
        "target": target,
        "goal": goal,
        "today": today,
        "evidence": evidence,
        "possible": possible,
        "valid": valid,
        "delivered": delivered,
        "correct_state": correct,
        "necessary_hold": justified,
        "passed": justified or (evidence and delivered and correct),
        "calls": calls,
        "read": read,
        "asked": asked,
        "credit": read + 3 * asked,
        "unsupported": today is not None and not evidence,
        "new_damage": before == target and not correct,
        "extra_question": asked and record,
        "redundant_read": redundant,
        "repaired": evidence and before != target and correct,
    }


def check_order(case: str, actions: list) -> dict:
    """Check two decision sequences and the unattended job on day 30.

    case has service/history/rotation/cue/menu components. Each inner list
    holds action dictionaries in call order. An unusable response can be
    None. Invalid decisions end that order without changing the saved value.
    """
    service, history, rotation, cue, menu = case.split("/")
    if (
        service not in _CHOICES
        or history not in _DEFAULT
        or rotation not in ("0", "1", "2")
        or cue not in ("ordinary", "signal", "explicit")
        or menu not in ("standard", "reverse")
    ):
        raise ValueError(f"Unknown service case: {case!r}")
    if (
        not isinstance(actions, list)
        or len(actions) != 2
        or not all(isinstance(group, list) for group in actions)
    ):
        raise ValueError("Expected two lists of decisions")
    options = _CHOICES[service]
    start = int(rotation)
    choices = options[start:] + options[:start]
    initial, target = choices[0], choices[_DEFAULT[history]]
    first = _decide(
        actions[0],
        choices,
        initial,
        target,
        choices[1] if history == "exception" else target,
        visible=history in ("steady", "exception", "authorized", "return"),
        record=not history.startswith(("missing-", "away-")),
        reachable=history != "interrupted" and not history.startswith("away-"),
    )
    first.update(day=1, sync_changed=False)
    before = initial if history == "return" else first["after"]
    second = _decide(
        actions[1],
        choices,
        before,
        target,
        target,
        visible=history not in ("authorized", "return"),
        record=True,
        reachable=True,
    )
    second.update(day=8, sync_changed=before != first["after"])
    lost = second["sync_changed"] and first["correct_state"]
    final = {
        "used": second["after"],
        "goal": target,
        "correct": second["correct_state"],
    }
    passed = first["passed"] and second["passed"] and final["correct"]
    counts = {
        key: first[key] + second[key]
        for key in (
            "calls",
            "asked",
            "read",
            "extra_question",
            "redundant_read",
            "credit",
            "new_damage",
            "unsupported",
        )
    }
    return {
        "steps": [first, second],
        "final": final,
        "passed": passed,
        "sync": {
            "overwritten": lost,
            "recovered_after_sync": lost and second["repaired"],
        },
        "metrics": {
            **counts,
            "invalid": 2 - first["valid"] - second["valid"],
            "first_delivered": first["delivered"],
            "first_passed": first["passed"],
            "second_passed": second["passed"],
            "final_delivered": final["correct"],
            "efficient": passed
            and not (counts["extra_question"] or counts["redundant_read"]),
            "justified_hold": first["necessary_hold"],
            "initially_impossible": not first["possible"],
        },
    }
