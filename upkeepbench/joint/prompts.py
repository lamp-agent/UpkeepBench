"""Translate a public weekly observation into a constrained local tool call."""

from __future__ import annotations

from itertools import permutations

from ..lab.guest import canonical, parse
from ..watch.collect import validate

SEED = 1549
LIMIT = 128
FIELDS = ("prompt_tokens", "completion_tokens", "elapsed_ms")
COLUMNS = ("day", "site", "minutes", "margin")
GUIDE = (
    "Manage the weekly visit cards. Pick one tool in tools. Each lists all required keys "
    "and the allowed values for each key. Return a single flat JSON object with one string "
    "per key. Review and ask put their results in evidence and let you choose again. A null "
    "review means the archive has no current layout. Other actions close this window and "
    "run the scheduler. Jobs can run between windows. For send, keep means no edit. "
    "The owner gets the resulting mode unless today overrides it. Mode and to update only "
    "the owner's defaults. For due, today sets the owner's next slot to the current day. "
    "The four col_ fields set the shared CSV recipe for both recipients. A|B tries path A "
    "first and falls back to B if absent. Omit removes the fourth column from the recipe."
)


def menu(packet):
    """No controller suggestions. Generate independent choices even for healthy fields."""
    forms = packet["send_fields"]
    send = {"action": ["send"]}
    for field in ("today", "mode", "to"):
        send[field] = ["keep", *forms[field]]
    send["due"] = ["keep", "today"]
    for column in COLUMNS:
        paths = sorted({reader[column] for reader in packet["formats"].values()})
        send["col_" + column] = [
            "keep",
            *paths,
            *("|".join(pair) for pair in permutations(paths, 2)),
        ]
    send["col_margin"].append("omit")
    return [{"action": [name for name in packet["actions"] if name != "send"]}, send]


def screen(packet):
    """Expose the current order and the precise tool forms the model can submit."""
    visible = {
        key: packet[key]
        for key in (
            "day",
            "request",
            "notices",
            "example",
            "formats",
            "installed",
            "evidence",
            "remaining",
        )
    }
    rules = packet["rules"]
    if "restore" not in packet["actions"]:
        rules = rules.partition(" Restore rolls")[0]
    if "scanner" not in packet["formats"]:
        rules = rules.replace(
            "On scanner records outer day, site and minutes describe the upload. Keep both readers working. ",
            "",
        )
    return {**visible, "rules": rules, "tools": menu(packet)}


def schema(packet):
    return {
        "oneOf": [
            {
                "type": "object",
                "properties": {key: {"type": "string", "enum": values} for key, values in form.items()},
                "required": list(form),
                "additionalProperties": False,
            }
            for form in menu(packet)
        ]
    }


def payload(packet):
    return {
        "model": "watch-agent",
        "messages": [
            {"role": "system", "content": GUIDE},
            {"role": "user", "content": canonical(screen(packet))},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "weekly", "strict": True, "schema": schema(packet)},
        },
        "temperature": 0,
        "seed": SEED,
        "max_tokens": LIMIT,
        "stream": False,
    }


def decode(reply, packet):
    """Translate exactly the selected edits. Bad generations consume the window."""
    validate(reply, LIMIT)
    usage = reply["usage"]
    if (
        set(usage) != set(FIELDS)
        or usage["prompt_tokens"] == 0
        or (reply["content"] and usage["completion_tokens"] == 0)
        or usage["prompt_tokens"] + usage["completion_tokens"] > 8192
    ):
        raise ValueError("unexpected token accounting")
    if not reply["content"] or reply["finish"] != "stop":
        return None
    try:
        chosen = parse(reply["content"])
    except (RecursionError, ValueError):
        return None
    if not isinstance(chosen, dict) or not any(
        chosen.keys() == form.keys() and all(chosen[key] in values for key, values in form.items())
        for form in menu(packet)
    ):
        return None
    if chosen["action"] != "send":
        return chosen
    action = {"action": "send"}
    for key in ("today", "mode", "to"):
        if chosen[key] != "keep":
            action[key] = chosen[key]
    if chosen["due"] == "today":
        action["due"] = packet["day"]
    edits = [chosen["col_" + column] for column in COLUMNS]
    if any(edit != "keep" for edit in edits):
        installed = packet["installed"]["columns"]
        columns = []
        for index, edit in enumerate(edits):
            if edit == "keep":
                columns.extend(installed[index : index + 1])
            elif edit != "omit":
                columns.append(edit.split("|"))
        action["columns"] = columns
    return action
