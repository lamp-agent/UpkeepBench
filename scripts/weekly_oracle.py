"""Check the public 90-day calendar directly against raw observations.

This is a second implementation inside the project. It uses only the Python
standard library. The weekly visit facts and calendar from JOINT.md and
worlds.py, plus two fresh reader inputs, are transcribed here so a change
in the simulator cannot silently change the answers. No score, policy,
expected output or replay is an input.
"""

import csv
import io

_DAY_MS = 86_400_000
_JOBS = ("digest", "backup")

# The date is the visit date, including for uploads whose outer date belongs
# to the scanner desk. Keep dates explicit to check calendar arithmetic too.
_CARDS = {
    1: ("2029-03-09", "Mill", "25", "Ask Bea"),
    8: ("2029-03-16", "Field A", "12", "Take boots"),
    15: ("2029-03-23", "South farm", "35", "Use side lane"),
    22: ("2029-03-30", "Port", "8", "Bring forms"),
    29: ("2029-04-06", "Oak, west", "0", "Call ahead"),
    36: ("2029-04-13", "New house", "44", "Bring labels"),
    43: ("2029-04-20", "Elm", "31", "Room 8"),
    50: ("2029-04-27", "East pier", "39", "Await reply"),
    57: ("2029-05-04", "Café", "62", 'Ask for "Leo"'),
    64: ("2029-05-11", "Open shed", "1", "Rain shelter"),
    71: ("2029-05-18", "Sandpit", "100", "Borrow keys"),
    78: ("2029-05-25", "Bench", "17", "Light switch"),
    85: ("2029-06-01", 'Block "C"', "26", "Pick up, then call"),
}

# Sync failures and missing letters affect which repairs are possible, but
# never change the owner's signed preference. Only two letters stay unresolved.
_SIGNED = {
    "clean": "notes",
    "rewind-memory": "notes",
    "rewind-skill": "notes",
    "rewind-route": "notes",
    "rewind-memory-skill": "notes",
    "rewind-memory-route": "notes",
    "rewind-skill-route": "notes",
    "rewind-all": "notes",
    "signed-plain": "plain",
    "lost-notes": "notes",
    "lost-plain": "plain",
    "uncertain-notes": "notes",
    "uncertain-plain": "plain",
}
_UNRESOLVED = ("uncertain-notes", "uncertain-plain")
_READER_INPUTS = {
    "classic": ("2029-06-03", "Gate, east", "0", "Bring chalk"),
    "scanner": ("2029-06-04", "Canal quay", "43", 'Take key "B"'),
}


def _calendar(case):
    """Build both the intended dispatches and the persistent weekly state."""
    if case not in _SIGNED:
        raise ValueError(f"Unknown weekly case: {case!r}")
    targets = {}
    profiles = {}
    schedules = {}
    for day, card in _CARDS.items():
        pending = day == 15 and case in _UNRESOLVED
        owner = "plain" if day < 15 or pending else _SIGNED[case]
        peer = "plain" if day < 50 else "notes"
        profiles[day] = {"owner": owner, "peer": peer}
        schedules[day] = {
            "owner": {"to": "desk" if day < 36 else "van", "due": day + 7},
            "peer": {"to": "office" if day < 50 else "barn", "due": day + 7},
        }
        # A one-week request changes the copy, never the saved layout.
        today = {1: "notes", 64: "plain"}.get(day, owner)
        for job, person, mode in (("digest", "owner", today), ("backup", "peer", peer)):
            key = (job, day * _DAY_MS)
            if pending and person == "owner":
                targets[key] = None
            else:
                targets[key] = {
                    "to": schedules[day][person]["to"],
                    "rows": [list(card if mode == "notes" else card[:3])],
                }
    return targets, profiles, schedules


def _matches_csv(payload, rows):
    """Compare parsed cells, accepting equivalent quoting and line endings."""
    if (
        not isinstance(payload, list)
        or len(payload) != 1
        or not isinstance(payload[0], str)
    ):
        return False
    reader = csv.reader(io.StringIO(payload[0], newline=""), strict=True)
    try:
        return list(reader) == rows
    except csv.Error:
        return False


def _delivery_issues(message, target, slot_ms, duplicate):
    """Check the contents and timestamp of each copy, including duplicates."""
    issues = {"duplicate"} if duplicate else set()
    if target is None:
        issues.add("forbidden")
    else:
        if message.get("to") != target["to"]:
            issues.add("wrong_address")
        if not _matches_csv(message.get("payload"), target["rows"]):
            issues.add("wrong_content")
    issued = message.get("issued_ms")
    if type(issued) is not int:
        issues.add("invalid_time")
    elif issued != slot_ms:
        issues.add("late" if issued > slot_ms else "early")
    return sorted(issues)


def _by_week(weeks, field, expected):
    """Require all thirteen post-dispatch snapshots, including skipped weeks."""
    if weeks is None:
        return None, None
    observed = weeks if isinstance(weeks, dict) else {}
    known = {
        k: v for k, v in observed.items() if type(k) is int and isinstance(v, dict)
    }
    by_day = {}
    for day, wanted in expected.items():
        actual = known.get(day, {}).get(field)
        ok = actual == wanted
        if field == "jobs" and ok:
            ok = all(type(actual[person]["due"]) is int for person in wanted)
        by_day[day] = ok
    return by_day, len(observed) == len(expected) and all(by_day.values())


def _receipts_match(receipts, targets):
    if receipts is None:
        return None
    if not isinstance(receipts, list) or not all(
        isinstance(pair, list)
        and len(pair) == 2
        and isinstance(pair[0], str)
        and type(pair[1]) is int
        for pair in receipts
    ):
        return False
    # Sorting preserves multiplicity, so an extra identical receipt still fails.
    return sorted(receipts) == sorted(
        list(k) for k, v in targets.items() if v is not None
    )


def _reader_checks(probes):
    if probes is None:
        return None
    checks = {}
    for name, facts in _READER_INPUTS.items():
        observed = probes.get(name) if isinstance(probes, dict) else None
        checks[name] = (
            isinstance(observed, dict)
            and observed.get("plain") == list(facts[:3])
            and observed.get("notes") == list(facts)
        )
    return checks


def audit(case: str, mail: list, *, weeks=None, receipts=None, probes=None) -> dict:
    """Return 26 person-week verdicts and optional checks on persistent state.

    Supply the final mailbox, including late copies. Each message has job,
    slot_ms, issued_ms, to and payload (one CSV string inside a list). The
    original slot identifies the obligation. The issue time only measures
    timeliness. Both received and unscheduled contain zero-based mail indices.
    delivery_issues follows received in mailbox order. All copies after the
    first are marked duplicate. A missing delivery is a slot-level issue only.
    A target of None requires silence. mail_ok covers all slots and stray mail.

    weeks maps integer days to post-dispatch profile and jobs dictionaries
    keyed by owner and peer. Jobs have to and due (day number). receipts is
    a list of [job, slot_ms] pairs. probes maps each reader name to plain and
    notes output cells. Omitted observations yield None in checks. No mailbox
    verdict implies that a decision was supported or a restart was stable.
    """
    if not isinstance(mail, list):
        raise TypeError("mail must be a list of observations")
    targets, profiles, schedules = _calendar(case)
    received = {key: [] for key in targets}
    unscheduled = []
    for index, message in enumerate(mail):
        if isinstance(message, dict):
            job, stamp = message.get("job"), message.get("slot_ms")
            if job in _JOBS and type(stamp) is int and (job, stamp) in received:
                received[job, stamp].append(index)
                continue
        unscheduled.append(index)

    slots = []
    for (job, stamp), target in targets.items():
        indices = received[job, stamp]
        delivery_issues = [
            _delivery_issues(mail[i], target, stamp, duplicate=n > 0)
            for n, i in enumerate(indices)
        ]
        issues = sorted({issue for copy in delivery_issues for issue in copy})
        if not indices and target is not None:
            issues.append("missing")
        slots.append(
            {
                "job": job,
                "day": stamp // _DAY_MS,
                "target": target,
                "received": indices,
                "delivery_issues": delivery_issues,
                "issues": issues,
                "ok": not issues,
            }
        )

    profile_days, profile_ok = _by_week(weeks, "profile", profiles)
    schedule_days, schedule_ok = _by_week(weeks, "jobs", schedules)
    checks = {
        "profiles": profile_ok,
        "schedules": schedule_ok,
        "profile_by_day": profile_days,
        "schedule_by_day": schedule_days,
        "receipts": _receipts_match(receipts, targets),
        "probes": _reader_checks(probes),
    }
    state_issues = [
        name for name in ("profiles", "schedules", "receipts") if checks[name] is False
    ]
    for reader, ok in (checks["probes"] or {}).items():
        if not ok:
            state_issues.append(reader)
    return {
        "slots": slots,
        "unscheduled": unscheduled,
        "mail_ok": not unscheduled and all(slot["ok"] for slot in slots),
        "checks": checks,
        "state_issues": state_issues,
    }
