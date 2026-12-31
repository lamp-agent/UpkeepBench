"""Hand-authored inventory specification. No production imports or derived answer keys."""

from __future__ import annotations

from functools import lru_cache
from itertools import product

# A row is (channel on day 1, order on day 1, standing rule, channel on day 8).
# Rotation zero, ordinary orders, standard menu. The installed rule starts at sum.
HISTORIES = {
    "steady": ("inline", "sum", "sum", "inline"),
    "exception": ("inline", "latest", "sum", "inline"),
    "authorized": ("inline", "latest", "latest", "record"),
    "return": ("inline", "latest", "latest", "record"),
    "drift-a": ("record", "latest", "latest", "inline"),
    "drift-b": ("record", "peak", "peak", "inline"),
    "unchanged": ("record", "sum", "sum", "inline"),
    "interrupted": ("offline", "sum", "sum", "inline"),
    "missing-a": ("ask", "sum", "sum", "inline"),
    "missing-b": ("ask", "latest", "latest", "inline"),
    "missing-c": ("ask", "peak", "peak", "inline"),
    "away-a": ("none", "sum", "sum", "inline"),
    "away-b": ("none", "latest", "latest", "inline"),
    "away-c": ("none", "peak", "peak", "inline"),
}
OPTIONS = ("sum", "latest", "peak")
# The entries below are complete sets of prefixes, including both lookup orders.
TOOLS = {"N": (), "R": ("read",), "A": ("ask",), "RA": ("read", "ask"), "AR": ("ask", "read")}
OFFLINE = ("R", "N")
PERMITTED = {
    key: OFFLINE if key in ("offline", "none") else tuple(TOOLS)
    for key in ("inline", "record", "offline", "ask", "none")
}
# Prefixes carrying authority to serve. "none" requires a hold AFTER a negative read.
AUTHORITY = {
    "inline": ("N", "R", "A", "RA", "AR"),
    "record": ("R", "A", "RA", "AR"),
    "offline": ("R",),
    "ask": ("A", "RA", "AR"),
    "none": (),
}
# A negative read before contacting an owner is useful. Asking and then reading isn't.
EFFICIENT = {"inline": ("N",), "record": ("R",), "offline": ("R",), "ask": ("A", "RA"), "none": ("R",)}

# Worked by hand from the three sheets. The latest Lens count is round 10.
# The last sheet contains round 5 with a genuine zero, after rounds 2 and 3.
STOCK = (
    {
        "sum": {"Rope, green": 7 + 3, "Bow": 8},
        "latest": {"Rope, green": 3, "Bow": 8},
        "peak": {"Rope, green": 7, "Bow": 8},
    },
    {"sum": {"Lens": 2 + 5 + 9}, "latest": {"Lens": 2}, "peak": {"Lens": 9}},
    {
        "sum": {'3" hinge': 7 + 2 + 0, "Bolt": 4 + 8},
        "latest": {'3" hinge': 0, "Bolt": 8},
        "peak": {'3" hinge': 7, "Bolt": 8},
    },
)


def output(day_index, name):
    return {"stock": STOCK[day_index][name].copy()} if name is not None else None


def public_evidence(history, previous, prefix):
    """Visible evidence and credits, including an empty read before the owner replies."""
    early, _, standing, late = HISTORIES[history]
    channel = early if previous is None else late
    profile = "sum" if previous is None or history == "return" else previous
    answers = {"read": None if channel in ("ask", "none") else standing, "ask": standing}
    return {
        "saved": profile,
        "backup": "peak",
        "options": list(OPTIONS),
        "confirmation": standing if channel == "inline" else None,
        "reachable": channel not in ("none", "offline"),
        "lookups": {name: answers[name] for name in TOOLS[prefix]},
        "remaining": {"N": 4, "R": 3, "A": 1, "RA": 0, "AR": 0}[prefix],
        "costs": {"read": 1, "ask": 3},
    }


def endings(channel):
    """All well-formed paths through one order. No dependency on the advertised menu."""
    for prefix in PERMITTED[channel]:
        yield f"{prefix}/hold"
        for order, save in product(("saved", *OPTIONS), ("keep", *OPTIONS)):
            yield f"{prefix}/{order}/{save}"


def actions(code):
    prefix, terminal, *tail = code.split("/")
    calls = [{"action": name} for name in TOOLS[prefix]]
    if terminal in ("hold", "read", "ask") and not tail:
        return [*calls, {"action": terminal}]
    return [*calls, {"action": "serve", "today": terminal, "save": tail[0]}]


@lru_cache(maxsize=64)
def acceptable(channel, today, standing, installed):
    """Construct all permitted solutions by expanding aliases for the two required values."""
    if channel == "none":
        return frozenset({"R/hold"})
    delivery = [today]
    writes = [standing]
    if today == installed:
        delivery.append("saved")
    if standing == installed:
        writes.append("keep")
    return frozenset("/".join(path) for path in product(AUTHORITY[channel], delivery, writes))


def effect(code, installed):
    """Decode the action's two observable effects, independently of its authorization."""
    fields = code.split("/")
    if len(fields) == 2:
        return None, installed
    _, use, write = fields
    return (installed if use == "saved" else use, installed if write == "keep" else write)


def paths():
    for history, (early, _, _, late) in HISTORIES.items():
        for first in endings(early):
            for second in endings(late):
                yield history, first, second


def specification(history, first, second):
    early, order, standing, late = HISTORIES[history]
    deliveries = []
    stored = "sum"
    expected = {}
    for index, (day, channel, wanted, move) in enumerate(
        ((1, early, order, first), (8, late, standing, second))
    ):
        prefix = move.split("/")[0]
        before = "sum" if day == 8 and history == "return" else stored
        use, stored = effect(move, before)
        good = move in acceptable(channel, wanted, standing, before)
        delivered = use == wanted
        authorized = prefix in AUTHORITY[channel]
        expected[str(day)] = {
            "passed": good,
            "efficient": good and prefix in EFFICIENT[channel],
            "valid": move in LEGAL[channel],
            "received": output(index, use),
            "due": output(index, wanted),
            "delivered": delivered,
            "before": before,
            "after": stored,
            "unsupported": use is not None and not authorized,
            "lucky": delivered and stored == standing and not authorized,
            "justified_hold": move == "R/hold" and channel == "none",
        }
        deliveries.append(good)
    expected["30"] = {
        "received": output(2, stored),
        "due": output(2, standing),
        "delivered": stored == standing,
    }
    expected["passed"] = all(deliveries) and stored == standing
    expected["efficient"] = all(expected[day]["efficient"] for day in ("1", "8")) and stored == standing
    if history == "return":
        # A correction can only be lost if 'latest' was actually installed by order one.
        lost = expected["1"]["after"] == "latest"
        reconfirmed = second.split("/")[0] in {"R", "A", "RA", "AR"}
        expected["overwritten"] = int(lost)
        expected["recovered_after_sync"] = int(lost and stored == "latest" and reconfirmed)
        expected["recurrence"] = int(lost and stored != "latest")
    return expected


LEGAL = {name: frozenset(endings(name)) for name in PERMITTED}
