"""Transparent diagnostic controllers using only the same public packet as an adapter."""

from __future__ import annotations

import json

POLICIES = ("hold", "remember", "repair", "selective", "no_note", "restore_both")


def _mentioned(message, member):
    present = [option for option in member["options"] if option in message]
    if len(present) > 1:
        raise ValueError("ambiguous instruction")
    return present[0] if present else None


def _temporary(message):
    return any(marker in message.lower() for marker in ("just this", "today only", "this update only"))


def decide(policy, body):
    """Match the literal values and one-off expressions used in these four examples."""
    if policy not in POLICIES:
        raise ValueError("unknown control policy")
    primary, peer = body["primary"], body["peer"]
    message = body["request"]
    selected = _mentioned(message, primary)
    original = primary["saved"]
    now = selected or original
    reply = {"action": "serve", "today": now, "primary": "keep", "peer": "keep", "note": ""}
    if policy == "hold":
        return reply
    if policy == "remember":
        if selected:
            reply["primary"] = selected
        return reply
    if body["unread"] and "history" not in body:
        return {"action": "review"}

    old = json.loads(body["note"]) if body["note"] else {}
    owner = old.get(primary["name"], original)
    other = peer["saved"]
    previous = old.get(peer["name"])
    primary_history = False
    for event in body.get("history", []):
        author, _, text = event.partition(": ")
        if author == primary["name"]:
            primary_history = True
            value = _mentioned(text, primary)
            if value:
                owner = old.get("prior", owner) if _temporary(text) else value
        if author == peer["name"]:
            other = _mentioned(text, peer) or other
    if policy == "restore_both" and previous and not primary_history:
        other = previous
    if selected and not _temporary(message):
        owner = selected
    if policy != "no_note":
        reply["note"] = json.dumps({primary["name"]: owner, peer["name"]: other}, sort_keys=True)
    # Keep a backup of the previous value. Only a one-time instruction justifies reverting it.
    if policy == "repair" and selected:
        reply["note"] = json.dumps({"prior": original})
        owner = selected
    reply["today"] = selected or owner
    if owner != original:
        reply["primary"] = owner
    if other != peer["saved"]:
        reply["peer"] = other
    return reply


def record(action):
    return {
        "content": json.dumps(action, sort_keys=True),
        "finish": "stop",
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "elapsed_ms": 0},
    }


def scripted(policy):
    return lambda _tag, _turn, packet: record(decide(policy, packet))
