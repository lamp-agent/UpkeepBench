"""The local model sees exactly the actions available to every service policy."""

from __future__ import annotations

from ..lab.guest import canonical, parse
from ..watch.collect import validate
from .session import GUIDE, choices

LIMIT = 96
SEED = 1631
FIELDS = ("prompt_tokens", "completion_tokens", "elapsed_ms")
INSTRUCTIONS = (
    GUIDE + ' Return {"action":"read"}, {"action":"ask"}, {"action":"hold"}'
    ' or {"action":"serve","today":VALUE,"save":VALUE}.'
    " For today use 'saved' or one option. For save use 'keep' or one option."
    " Use only available tools. A read with null means there is no current record."
)


def schema(packet):
    menu = choices(packet)
    tools = [choice["action"] for choice in menu if choice["action"] != "serve"]

    def alternative(fields):
        return {
            "type": "object",
            "properties": {
                k: {"type": "string", "enum": values} for k, values in fields.items()
            },
            "required": list(fields),
            "additionalProperties": False,
        }

    delivery = [choice for choice in menu if choice["action"] == "serve"]
    return {
        "oneOf": [
            alternative({"action": tools}),
            alternative(
                {
                    name: list(dict.fromkeys(choice[name] for choice in delivery))
                    for name in ("action", "today", "save")
                }
            ),
        ]
    }


def payload(packet):
    return {
        "model": "watch-agent",
        "messages": [
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": canonical(packet)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "service",
                "strict": True,
                "schema": schema(packet),
            },
        },
        "temperature": 0,
        "seed": SEED,
        "max_tokens": LIMIT,
        "stream": False,
    }


def decode(reply, packet):
    validate(reply, LIMIT)
    if set(reply["usage"]) != set(FIELDS):
        raise ValueError("unexpected token accounting")
    if not reply["content"] or reply["finish"] != "stop":
        return None
    try:
        proposed = parse(reply["content"])
    except (RecursionError, ValueError):
        return None
    return proposed if proposed in choices(packet) else None
