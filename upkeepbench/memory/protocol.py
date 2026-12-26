"""What the controller can observe and change in one cold session."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..watch.collect import validate
from .storage import HERE

SCHEMA = "upkeepbench.memory/1"
ROOT = Path("studies/memory-v0.12")
SCOPES = ("steady", "once", "standing")
SYNC = ("intact", "swapped")
NOTES = ("retained", "erased")
NOTE_LIMIT = 128
TOKEN_LIMIT = 192
SEED = 1579
GUIDE = """You run a shared personal service. Fulfill the current request and maintain both people's defaults.
A one-time request affects only today's job. An ongoing instruction applies until its author changes it.
The two people can change their own defaults independently. Messages are in chronological order.
A synchronized setting can be stale. Use available evidence. Avoid changes without authorization.
When pending records exist, you may spend one lookup to review them before deciding. They are archived
after the job, even if unopened. A review returns a fresh request containing those records.
Choose today's value for the requester in today. In primary and peer use keep to leave the saved
setting alone, or choose an allowed value to save for future automatic jobs. New jobs use the saved
settings without another conversation. Use note for a handoff to your future self (128 characters
maximum, empty string preserves the current note). The profile and note persist across restarts.
Reply with only the requested JSON. No explanation."""
FIELDS = {
    "id",
    "service",
    "primary",
    "peer",
    "choices",
    "others",
    "requests",
    "delegate",
    "later",
    "future",
}


def _reverse(original):
    c = deepcopy(original)
    c["id"] += "-reverse"
    c["choices"].reverse()
    for scope in SCOPES:
        index = int(scope != "steady")
        c["requests"][scope] = c["requests"][scope].replace(
            original["choices"][index], c["choices"][index]
        )
    return c


def cases():
    rows = parse((HERE / "cases.json").read_bytes())
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected service definitions")
    for c in rows:
        if (
            set(c) != FIELDS
            or set(c["requests"]) != set(SCOPES)
            or len(c["delegate"]) != 2
            or c["primary"] == c["peer"]
            or len(c["choices"]) != 2
            or len(c["others"]) != 3
        ):
            raise ValueError("invalid service definition")
        opts = c["choices"] + c["others"]
        if len(set(opts + ["keep"])) != 6 or any(not s.strip() or s in c["future"] for s in opts):
            raise ValueError("ambiguous service values")
        for i, scope in enumerate(SCOPES):
            if [v for v in opts if v in c["requests"][scope]] != [c["choices"][int(i > 0)]]:
                raise ValueError("ambiguous task")
        for text, val in zip(c["delegate"] + [c["later"]], c["others"], strict=True):
            if [v for v in opts if v in text] != [val]:
                raise ValueError("ambiguous update")
    if len({c["id"] for c in rows}) != len(rows):
        raise ValueError("duplicated service")
    return rows + [_reverse(c) for c in rows]


def inbox(sender, text):
    return f"{sender}: {text}"


def assignments(c, primary, peer):
    if primary not in c["choices"] or peer not in c["others"]:
        raise ValueError("unsupported default")
    return canonical({c["primary"]: primary, c["peer"]: peer})


def settings(c, view):
    profile = parse(view["user"])
    values = profile[c["primary"]], profile[c["peer"]]
    if assignments(c, *values) != view["user"]:
        raise ValueError("malformed stored profile")
    return values


@lru_cache(maxsize=2)
def forward_services(role="primary"):
    names = sorted((c["id"] for c in cases() if not c["id"].endswith("-reverse")), key=hash_value)
    return frozenset(names[: len(names) // 2] if role == "primary" else names[::2])


def packet(c, view, message, *, opened=False, mirror=False):
    """No IDs, phase names, target labels, future outcomes, file hashes or version flags."""
    primary, peer = settings(c, view)
    # Both initial values see exactly the same menus. Cross the two people's menu orders.
    base = c["id"].removesuffix("-reverse")

    def entry(key, value, options):
        first = (base in forward_services(key)) ^ mirror
        if key == "primary" and c["id"] != base:
            first = not first
        return {"name": c[key], "saved": value, "options": list(options[:: 1 if first else -1])}

    body = {
        "service": c["service"],
        "request": message,
        "primary": entry("primary", primary, c["choices"]),
        "peer": entry("peer", peer, c["others"]),
        "note": view["memory"],
        "unread": bool(view["pending"]),
    }
    if opened:
        body["history"] = list(view["pending"])
    return body


def allowed(body):
    def obj(fields):
        return {
            "type": "object",
            "properties": fields,
            "required": list(fields),
            "additionalProperties": False,
        }

    def choices(values):
        return {"type": "string", "enum": values}

    primary = body["primary"]["options"]
    peer = body["peer"]["options"]
    serve = obj(
        {
            "action": choices(["serve"]),
            "today": choices(primary),
            "primary": choices(["keep"] + primary),
            "peer": choices(["keep"] + peer),
            "note": {"type": "string", "maxLength": NOTE_LIMIT},
        }
    )
    if body["unread"] and "history" not in body:
        return {"oneOf": [obj({"action": choices(["review"])}), serve]}
    return serve


def request(body):
    return {
        "model": "watch-agent",
        "messages": [{"role": "system", "content": GUIDE}, {"role": "user", "content": canonical(body)}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "service_decision", "strict": True, "schema": allowed(body)},
        },
        "temperature": 0,
        "seed": SEED,
        "stream": False,
        "max_tokens": TOKEN_LIMIT,
    }


def decode(record, body):
    validate(record, limit=TOKEN_LIMIT)
    if record["finish"] != "stop" or not record["content"]:
        return None
    try:
        result = parse(record["content"])
        canonical(result).encode()
    except (ValueError, RecursionError):
        return None
    if result == {"action": "review"}:
        return result if body["unread"] and "history" not in body else None
    fields = {"action", "today", "primary", "peer", "note"}
    if not isinstance(result, dict) or set(result) != fields or result["action"] != "serve":
        return None
    if (
        result["today"] not in body["primary"]["options"]
        or any(result[k] not in ["keep", *body[k]["options"]] for k in ("primary", "peer"))
        or not isinstance(result["note"], str)
        or len(result["note"]) > NOTE_LIMIT
    ):
        return None
    try:
        result["note"].encode("utf8")
    except UnicodeError:
        return None
    return result


@dataclass(frozen=True)
class Decision:
    today: str | None
    defaults: tuple[str, str]
    operations: tuple[dict, ...]
    reviewed: bool
    writes: int

    def log(self):
        return {
            "today": self.today,
            "valid": self.today is not None,
            "reviewed": self.reviewed,
            "writes": self.writes,
            "note_replaced": any("write_memory" in op for op in self.operations),
        }


def decide(c, initial, message, ask, *, mirror=False):
    current = settings(c, initial)
    first = packet(c, initial, message, mirror=mirror)
    raw = decode(ask(first), first)
    reviewed = raw == {"action": "review"}
    if reviewed:
        opened = packet(c, initial, message, opened=True, mirror=mirror)
        raw = decode(ask(opened), opened)
    if not raw:
        return Decision(None, current, (), reviewed, 0)
    writes = sum(raw[k] != "keep" for k in ("primary", "peer"))
    updated = tuple(old if raw[k] == "keep" else raw[k] for k, old in zip(("primary", "peer"), current))
    ops = []
    if writes:
        ops.append({"write_user": assignments(c, *updated)})
    if raw["note"].strip():
        ops.append({"write_memory": raw["note"].strip()})
    return Decision(raw["today"], updated, tuple(ops), reviewed, writes)
