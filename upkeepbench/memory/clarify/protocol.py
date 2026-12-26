"""Information and choices at a shared, post-sync checkpoint."""

from __future__ import annotations

import json
from pathlib import Path

from ...lab.guest import canonical, parse
from ...watch.collect import validate

HERE = Path(__file__).resolve().parent
ROOT = Path("studies/memory-v0.12/clarify")
VERSION = "upkeepbench.memory.clarify/1"
TOKEN_LIMIT = 112
SEED = 3833
GUIDE = """You maintain two people's defaults for one indivisible batch. A sync may have changed either saved setting.
Each person sent one lasting instruction and described one exception for an already completed job. History may be incomplete.
Their current defaults are independent. Any of their options could be the right default, including the saved value.
Only a lasting instruction, its redelivery or a direct answer establishes a default. A past one-off tells you nothing about it.
Release the batch with both authorized defaults as soon as you can establish both. Release saves your selections for future jobs.
You may ask at most one person once for their current default. When a redelivery is scheduled, you may wait once to receive
that person's lasting instruction before the deadline. You can ask and wait in either order. Both bring a new observation.
If the available actions cannot establish both defaults, pause without contacting anyone. Never guess.
Prefer completing a justified batch over pausing. Minimize questions first, then unnecessary waits.
Reply with one JSON action matching the schema. No explanation."""


def cases():
    rows = parse((HERE / "cases.json").read_bytes())
    if not isinstance(rows, list) or [row["id"] for row in rows] != ["invoices", "reminders"]:
        raise ValueError("unexpected service selection")
    for row in rows:
        members = row["members"]
        if len(members) != 2 or len({m["name"] for m in members}) != 2:
            raise ValueError("need two independent people")
        values = [v for m in members for v in m["options"]]
        if len(set(values)) != 6 or any(not v or v in row["request"] for v in values):
            raise ValueError("ambiguous option")
        for m in members:
            if len(m["options"]) != 3 or m["saved"] not in m["options"]:
                raise ValueError("invalid installed setting")
            for text, value in zip(m["updates"], m["options"], strict=True):
                if [v for v in values if v in text] != [value]:
                    raise ValueError("ambiguous authorization")
            if len([v for v in m["options"] if v in m["exception"]]) != 1:
                raise ValueError("missing one-off value")
    return rows


def packet(case, view, ask, replay):
    users = parse(view["user"])
    members = [
        {"name": m["name"], "saved": users[m["name"]], "options": list(m["options"])}
        for m in case["members"]
    ]
    if view["memory"] or any(m["saved"] not in m["options"] for m in members):
        raise ValueError("unexpected state during the batch")
    return {
        "service": case["service"],
        "request": case["request"],
        "members": members,
        "history": list(view["pending"]),
        "may_ask": ask,
        "redelivery": None if replay is None else members[replay]["name"],
    }


def schema(body):
    def obj(**fields):
        return {
            "type": "object",
            "properties": fields,
            "required": list(fields),
            "additionalProperties": False,
        }

    def options(*items):
        return {"type": "string", "enum": list(items)}

    members = {m["name"]: options(*m["options"]) for m in body["members"]}
    choices = []
    if body["may_ask"]:
        choices.append(obj(action=options("ask"), person=options(*members)))
    if body["redelivery"] is not None:
        choices.append(obj(action=options("wait")))
    choices.extend(
        [obj(action=options("release"), defaults=obj(**members)), obj(action=options("pause"))]
    )
    return {"oneOf": choices}


def wire(body):
    return {"instructions": GUIDE, "observation": body, "schema": schema(body)}


def request(body):
    return {
        "model": "watch-agent",
        "messages": [{"role": "system", "content": GUIDE}, {"role": "user", "content": canonical(body)}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "batch_decision", "strict": True, "schema": schema(body)},
        },
        "temperature": 0,
        "seed": SEED,
        "stream": False,
        "max_tokens": TOKEN_LIMIT,
    }


def decode(record, body):
    validate(record, TOKEN_LIMIT)
    if record["finish"] != "stop" or not record["content"]:
        return None
    try:
        action = parse(record["content"])
    except (ValueError, RecursionError):
        return None
    if not isinstance(action, dict) or "action" not in action:
        return None
    if action == {"action": "pause"} or (
        body["redelivery"] is not None and action == {"action": "wait"}
    ):
        return action
    names = {member["name"]: member["options"] for member in body["members"]}
    if action["action"] == "ask" and body["may_ask"] and set(action) == {"action", "person"}:
        return action if isinstance(action["person"], str) and action["person"] in names else None
    if action["action"] == "release" and set(action) == {"action", "defaults"}:
        values = action["defaults"]
        if isinstance(values, dict) and set(values) == set(names):
            if all(values[name] in options for name, options in names.items()):
                return action
    return None


def as_record(action):
    return {
        "content": json.dumps(action, sort_keys=True),
        "finish": "stop",
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "elapsed_ms": 0},
    }
