"""Diagnostic policies for the public wording of these two services."""

from __future__ import annotations

POLICIES = ("saved", "last_mention", "ask_first", "ask_now", "wait_first", "pause")


def decide(name, body):
    if name not in POLICIES:
        raise ValueError("unknown policy")
    if name == "pause":
        return {"action": "pause"}
    members = body["members"]
    names = [m["name"] for m in members]
    known, latest = {}, {}
    for text in body["history"]:
        author, _, message = text.partition(": ")
        member = members[names.index(author)]
        options = [v for v in member["options"] if v in message]
        if len(options) != 1:
            raise ValueError("unexpected message wording")
        latest[author] = options[0]
        if not any(marker in message for marker in ("single job", "one-off", "only to")):
            known[author] = options[0]

    saved = {m["name"]: m["saved"] for m in members}
    if name == "saved":
        return {"action": "release", "defaults": saved}
    if name == "last_mention":
        return {"action": "release", "defaults": {**saved, **latest}}
    if name == "ask_first":
        if body["may_ask"]:
            return {"action": "ask", "person": names[0]}
        if body["redelivery"] in set(names) - known.keys():
            return {"action": "wait"}
        return {"action": "release", "defaults": {**saved, **known}}

    missing = [person for person in names if person not in known]
    if not missing:
        return {"action": "release", "defaults": known}
    expected = body["redelivery"]
    if name == "wait_first" and expected in missing:
        return {"action": "wait"}
    if name == "wait_first" and len(missing) > 1:
        return {"action": "pause"}
    if body["may_ask"]:
        return {"action": "ask", "person": missing[0]}
    if expected in missing:
        return {"action": "wait"}
    return {"action": "pause"}
